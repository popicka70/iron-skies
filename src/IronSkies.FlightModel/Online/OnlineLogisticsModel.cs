using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Online;

/// <summary>Tactical status of a rear-to-front supply link displayed in the Ready Room / Kneeboard (Spec 0129).</summary>
public enum LogisticsLinkStatus : byte
{
    Intact = 0,
    DepotDamaged = 1,
    BridgeCut = 2,
    RailCut = 3,
    ConvoyEnRoute = 4,
}

/// <summary>Active interdiction cut stalling throughput on a supply link until engineers repair it.</summary>
public enum LogisticsCutKind : byte
{
    None = 0,
    BridgeCut = 1,
    RailCut = 2,
}

/// <summary>Mutable runtime state for one directed rear-to-front supply link (contiguous array, 0 B/tick).</summary>
public struct LogisticsLinkRuntimeState
{
    public string Id, Coalition, SourceTargetId, BridgeTargetId;
    public int CoalitionIndex;
    public LogisticsCorridorKind CorridorKind;
    public bool RailCuttable;
    public double NominalRatePerMinute, RepairSeconds;
    public double SourceHealth01, RepairRemainingSeconds, ConvoyEnRouteRemainingSeconds;
    public double Throughput01, EffectiveRatePerMinute;
    public LogisticsCutKind CutKind;
    public LogisticsLinkStatus Status;
    public double FromLat, FromLon, ToLat, ToLon;
}

/// <summary>Mutable runtime logistics state for one operation airfield (contiguous array, 0 B/tick).</summary>
public struct AirfieldLogisticsState
{
    public string AirfieldId;
    public int AirfieldIndex;
    public AirfieldTier Tier;
    public double ReadinessPercent, MinReadinessFloorPercent;
    public int TotalPadCount, ClosedPadCount;
    public double IncomingSupplyRatePerMin, NominalSupplyRatePerMin, ReplenishMultiplier;
    public bool EwrDamaged, NeedsResupply;
}

/// <summary>Per-static-target destruction &amp; repair masks persisted across dynamic campaign cycles (Spec 0129).</summary>
public struct TargetPersistenceState
{
    public string TargetId;
    public double Health01;
    public bool Destroyed;
    public ulong FacilityComponentMask;
    public ulong BridgeSpanMask;
    public bool RailCut;
    public double EwrRadarHealth;
}

/// <summary>Outcome returned when a surviving AI supply convoy completes delivery to a friendly airfield.</summary>
public readonly record struct ConvoyDeliveryResult(
    bool Succeeded,
    string AirfieldId,
    double ReadinessBefore,
    double ReadinessAfter,
    int PadsReopened,
    int ScarcePlanesReplenished);

/// <summary>
/// Authoritative engine-free rear-to-front supply chain simulation (ADR-0063 Phase 3 / Spec 0129):
/// couples strategic facility health, bridge collapses, rail cuts, engineer repair timers, and
/// surviving supply convoys to airfield readiness, pad availability, and scarce-aircraft replenishment.
/// <see cref="Tick"/> and <see cref="SyncFromDirector"/> execute with strictly zero heap allocations.
/// </summary>
public sealed class OnlineLogisticsModel
{
    /// <summary>Minimum baseline readiness floor guaranteed for rear strategic airfields (prevents map wipe).</summary>
    public const double RearStrategicReadinessFloorPercent = 50.0;

    /// <summary>Readiness threshold below which damaged forward/tactical spawn pads begin closing.</summary>
    public const double PadClosureThresholdPercent = 30.0;

    /// <summary>Passive airfield readiness recovery (% per second) per unit of incoming supply rate/min.</summary>
    public const double PassiveRepairPerSupplyUnitPerSecond = 0.005;

    public const double DefaultConvoyReadinessBonusPercent = 12.0;
    public const int DefaultConvoyScarcePlaneBonus = 1;

    private readonly OperationDefinition _operation;
    private readonly LogisticsLinkRuntimeState[] _links;
    private readonly int[] _linkSourceTargetIndices;
    private readonly int[] _linkBridgeTargetIndices;
    private readonly int[][] _linkTargetAirfieldIndices;
    private readonly AirfieldLogisticsState[] _airfields;
    private readonly TargetPersistenceState[] _targets;
    private readonly double[] _lastSyncedTargetHealth;
    private readonly double[] _coalitionElasticity;
    private readonly int[] _manualClosedPadFloor;
    private readonly int[] _lastAirfieldReadinessInt;
    private readonly int[] _lastAirfieldClosedPads;
    private readonly LogisticsLinkStatus[] _lastLinkStatuses;

    public OnlineLogisticsModel(
        OperationDefinition operation,
        SpawnSlotManager? spawnSlots = null,
        int padsPerAirfield = SpawnSlotManager.DefaultApronPadsPerAirfield)
    {
        _operation = operation ?? throw new ArgumentNullException(nameof(operation));
        OperationDefinition.Validate(operation);
        int padTotal = padsPerAirfield < 1 ? SpawnSlotManager.DefaultApronPadsPerAirfield : padsPerAirfield;

        _coalitionElasticity = new double[operation.Coalitions.Length];
        for (int c = 0; c < _coalitionElasticity.Length; c++) _coalitionElasticity[c] = 1.0;

        _targets = new TargetPersistenceState[operation.StaticTargets.Length];
        _lastSyncedTargetHealth = new double[operation.StaticTargets.Length];
        for (int t = 0; t < operation.StaticTargets.Length; t++)
        {
            OperationStaticTargetDef td = operation.StaticTargets[t];
            _targets[t] = new TargetPersistenceState
            {
                TargetId = td.Id,
                Health01 = 1.0,
                Destroyed = false,
                FacilityComponentMask = 0UL,
                BridgeSpanMask = 0UL,
                RailCut = false,
                EwrRadarHealth = td.Kind == StaticTargetKind.AaaRadar ? 1.0 : 0.0,
            };
            _lastSyncedTargetHealth[t] = 1.0;
        }

        _airfields = new AirfieldLogisticsState[operation.Airfields.Length];
        _manualClosedPadFloor = new int[operation.Airfields.Length];
        _lastAirfieldReadinessInt = new int[operation.Airfields.Length];
        _lastAirfieldClosedPads = new int[operation.Airfields.Length];
        for (int a = 0; a < operation.Airfields.Length; a++)
        {
            OperationAirfieldDef af = operation.Airfields[a];
            double floor = af.Tier == AirfieldTier.Strategic ? RearStrategicReadinessFloorPercent : 0.0;
            _airfields[a] = new AirfieldLogisticsState
            {
                AirfieldId = af.AirfieldId,
                AirfieldIndex = a,
                Tier = af.Tier,
                ReadinessPercent = 100.0,
                MinReadinessFloorPercent = floor,
                TotalPadCount = padTotal,
                ClosedPadCount = 0,
                IncomingSupplyRatePerMin = 0.0,
                NominalSupplyRatePerMin = 0.0,
                ReplenishMultiplier = 1.0,
                EwrDamaged = false,
                NeedsResupply = false,
            };
            _lastAirfieldReadinessInt[a] = 100;
            _lastAirfieldClosedPads[a] = 0;
        }

        IReadOnlyList<OperationLogisticsLink> resolvedLinks = OperationDefinition.ResolveLogisticsLinks(operation);
        _links = new LogisticsLinkRuntimeState[resolvedLinks.Count];
        _linkSourceTargetIndices = new int[resolvedLinks.Count];
        _linkBridgeTargetIndices = new int[resolvedLinks.Count];
        _linkTargetAirfieldIndices = new int[resolvedLinks.Count][];
        _lastLinkStatuses = new LogisticsLinkStatus[resolvedLinks.Count];

        for (int i = 0; i < resolvedLinks.Count; i++)
        {
            OperationLogisticsLink def = resolvedLinks[i];
            int colIdx = operation.FindCoalitionIndex(def.Coalition);
            int srcIdx = operation.FindStaticTargetIndex(def.SourceTargetId);
            int brIdx = operation.FindStaticTargetIndex(def.BridgeTargetId);
            _linkSourceTargetIndices[i] = srcIdx;
            _linkBridgeTargetIndices[i] = brIdx;

            var afIndices = new List<int>(def.TargetAirfieldIds.Length);
            for (int k = 0; k < def.TargetAirfieldIds.Length; k++)
            {
                int afIdx = operation.FindAirfieldIndex(def.TargetAirfieldIds[k]);
                if (afIdx >= 0) afIndices.Add(afIdx);
            }

            _linkTargetAirfieldIndices[i] = afIndices.ToArray();
            ResolveLinkEndpoints(operation, spawnSlots, srcIdx, brIdx, _linkTargetAirfieldIndices[i], colIdx,
                out double fromLat, out double fromLon, out double toLat, out double toLon);

            _links[i] = new LogisticsLinkRuntimeState
            {
                Id = def.Id,
                Coalition = colIdx >= 0 ? operation.Coalitions[colIdx].Id : def.Coalition,
                CoalitionIndex = colIdx,
                CorridorKind = def.CorridorKind,
                SourceTargetId = def.SourceTargetId,
                BridgeTargetId = def.BridgeTargetId,
                RailCuttable = def.RailCuttable,
                NominalRatePerMinute = def.NominalRatePerMinute,
                RepairSeconds = def.RepairSeconds,
                SourceHealth01 = 1.0,
                CutKind = LogisticsCutKind.None,
                RepairRemainingSeconds = 0.0,
                ConvoyEnRouteRemainingSeconds = 0.0,
                Throughput01 = 1.0,
                EffectiveRatePerMinute = def.NominalRatePerMinute,
                Status = LogisticsLinkStatus.Intact,
                FromLat = fromLat,
                FromLon = fromLon,
                ToLat = toLat,
                ToLon = toLon,
            };
            _lastLinkStatuses[i] = LogisticsLinkStatus.Intact;
        }

        RecomputeSupplyAndAirfields(dt: 0.0, planeset: null);
        LogisticsDirty = true;
    }

    public OperationDefinition Operation => _operation;
    public ReadOnlySpan<LogisticsLinkRuntimeState> Links => _links;
    public ReadOnlySpan<AirfieldLogisticsState> Airfields => _airfields;
    public ReadOnlySpan<TargetPersistenceState> Targets => _targets;
    public bool LogisticsDirty { get; private set; }

    public void ClearDirtyFlag() => LogisticsDirty = false;
    public void MarkDirty() => LogisticsDirty = true;

    public int FindLinkIndex(string? linkId)
    {
        if (string.IsNullOrWhiteSpace(linkId)) return -1;
        string trimmed = linkId.Trim();
        for (int i = 0; i < _links.Length; i++)
            if (string.Equals(_links[i].Id, trimmed, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    public int FindAirfieldIndex(string? airfieldId) => _operation.FindAirfieldIndex(airfieldId);

    public int FindTargetIndex(string? targetId) => _operation.FindStaticTargetIndex(targetId);

    public double GetCoalitionSupplyElasticity(int coalitionIndex) =>
        coalitionIndex >= 0 && coalitionIndex < _coalitionElasticity.Length ? _coalitionElasticity[coalitionIndex] : 1.0;

    public void SetCoalitionSupplyElasticity(int coalitionIndex, double elasticity)
    {
        if (coalitionIndex < 0 || coalitionIndex >= _coalitionElasticity.Length || !double.IsFinite(elasticity)) return;
        _coalitionElasticity[coalitionIndex] = DeterministicMath.Clamp(elasticity, 0.5, 2.0);
        RecomputeSupplyAndAirfields(0.0, null);
        LogisticsDirty = true;
    }

    public void SetCoalitionSupplyElasticity(string coalitionId, double elasticity) =>
        SetCoalitionSupplyElasticity(_operation.FindCoalitionIndex(coalitionId), elasticity);

    /// <summary>Updates depot/facility health (0..1) and scales output of all links sourced from that target.</summary>
    public bool SetFacilityHealth(string targetId, double health01, ulong componentMask = 0UL)
    {
        int tIdx = FindTargetIndex(targetId);
        if (tIdx < 0 || !double.IsFinite(health01)) return false;
        double clamped = DeterministicMath.Clamp(health01, 0.0, 1.0);
        ref TargetPersistenceState tp = ref _targets[tIdx];
        tp.Health01 = clamped;
        tp.Destroyed = clamped <= 0.05;
        if (componentMask != 0UL) tp.FacilityComponentMask = componentMask;
        if (_operation.StaticTargets[tIdx].Kind == StaticTargetKind.AaaRadar)
        {
            tp.EwrRadarHealth = clamped;
            MarkAirfieldEwrFromTarget(tIdx, clamped < 0.5);
        }

        for (int i = 0; i < _links.Length; i++)
        {
            if (_linkSourceTargetIndices[i] == tIdx)
                _links[i].SourceHealth01 = clamped;
        }

        RecomputeSupplyAndAirfields(0.0, null);
        LogisticsDirty = true;
        return true;
    }

    public bool SetTargetDamageMasks(
        string targetId, ulong facilityComponentMask, ulong bridgeSpanMask, bool railCut, double ewrRadarHealth)
    {
        int tIdx = FindTargetIndex(targetId);
        if (tIdx < 0) return false;
        ref TargetPersistenceState tp = ref _targets[tIdx];
        tp.FacilityComponentMask = facilityComponentMask;
        tp.BridgeSpanMask = bridgeSpanMask;
        tp.RailCut = railCut;
        if (double.IsFinite(ewrRadarHealth)) tp.EwrRadarHealth = DeterministicMath.Clamp(ewrRadarHealth, 0.0, 1.0);
        LogisticsDirty = true;
        return true;
    }

    /// <summary>Stalls every link crossing <paramref name="bridgeTargetId"/> until its engineer repair timer elapses.</summary>
    public int NotifyBridgeCut(string bridgeTargetId, ulong collapsedSpanMask = 1UL)
    {
        int tIdx = FindTargetIndex(bridgeTargetId);
        if (tIdx >= 0)
        {
            _targets[tIdx].BridgeSpanMask |= collapsedSpanMask == 0UL ? 1UL : collapsedSpanMask;
            _targets[tIdx].Health01 = 0.0;
            _targets[tIdx].Destroyed = true;
        }

        int affected = 0;
        for (int i = 0; i < _links.Length; i++)
        {
            bool matches = (tIdx >= 0 && _linkBridgeTargetIndices[i] == tIdx)
                || string.Equals(_links[i].BridgeTargetId, bridgeTargetId, StringComparison.OrdinalIgnoreCase);
            if (!matches) continue;
            _links[i].CutKind = LogisticsCutKind.BridgeCut;
            _links[i].RepairRemainingSeconds = _links[i].RepairSeconds;
            _links[i].Throughput01 = 0.0;
            _links[i].EffectiveRatePerMinute = 0.0;
            _links[i].Status = LogisticsLinkStatus.BridgeCut;
            affected++;
        }

        if (affected > 0)
        {
            RecomputeSupplyAndAirfields(0.0, null);
            LogisticsDirty = true;
        }

        return affected;
    }

    /// <summary>Cuts rail-cuttable supply link(s) by link ID or source railyard target ID until engineer repair elapses.</summary>
    public int NotifyRailCut(string linkIdOrTargetId)
    {
        if (string.IsNullOrWhiteSpace(linkIdOrTargetId)) return 0;
        string trimmed = linkIdOrTargetId.Trim();
        int tIdx = FindTargetIndex(trimmed);
        if (tIdx >= 0) _targets[tIdx].RailCut = true;

        int affected = 0;
        for (int i = 0; i < _links.Length; i++)
        {
            if (!_links[i].RailCuttable) continue;
            bool matches = string.Equals(_links[i].Id, trimmed, StringComparison.OrdinalIgnoreCase)
                || (tIdx >= 0 && _linkSourceTargetIndices[i] == tIdx);
            if (!matches) continue;
            _links[i].CutKind = LogisticsCutKind.RailCut;
            _links[i].RepairRemainingSeconds = _links[i].RepairSeconds;
            _links[i].Throughput01 = 0.0;
            _links[i].EffectiveRatePerMinute = 0.0;
            _links[i].Status = LogisticsLinkStatus.RailCut;
            affected++;
        }

        if (affected > 0)
        {
            RecomputeSupplyAndAirfields(0.0, null);
            LogisticsDirty = true;
        }

        return affected;
    }

    /// <summary>Marks an intact link as having a live AI supply convoy/train/ship en route.</summary>
    public bool NotifyConvoyLaunched(string linkId, double estimatedTransitSeconds = 300.0)
    {
        int idx = FindLinkIndex(linkId);
        if (idx < 0 || !double.IsFinite(estimatedTransitSeconds) || estimatedTransitSeconds <= 0.0) return false;
        _links[idx].ConvoyEnRouteRemainingSeconds = DeterministicMath.Clamp(estimatedTransitSeconds, 1.0, 7200.0);
        RecomputeSupplyAndAirfields(0.0, null);
        LogisticsDirty = true;
        return true;
    }

    /// <summary>Credits a surviving AI supply convoy delivery to accelerate airfield repair and scarce-plane replenishment.</summary>
    public ConvoyDeliveryResult CreditConvoyDelivery(
        string coalitionId,
        string airfieldId,
        double readinessBonusPercent = DefaultConvoyReadinessBonusPercent,
        int scarcePlaneBonus = DefaultConvoyScarcePlaneBonus,
        CoalitionPlaneset? planeset = null)
    {
        int afIdx = FindAirfieldIndex(airfieldId);
        int colIdx = _operation.FindCoalitionIndex(coalitionId);
        if (afIdx < 0 || colIdx < 0) return new(false, airfieldId ?? string.Empty, 0.0, 0.0, 0, 0);

        int ownerCol = planeset is not null
            ? planeset.GetAirfieldCoalitionIndex(afIdx)
            : _operation.FindCoalitionIndex(_operation.Airfields[afIdx].Coalition);
        if (ownerCol != colIdx) return new(false, _airfields[afIdx].AirfieldId, _airfields[afIdx].ReadinessPercent, _airfields[afIdx].ReadinessPercent, 0, 0);

        double bonus = double.IsFinite(readinessBonusPercent) ? DeterministicMath.Max(0.0, readinessBonusPercent) : 0.0;
        ApplyAirfieldResupply(
            _airfields[afIdx].AirfieldId, bonus, scarcePlaneBonus, repairEwr: _airfields[afIdx].ReadinessPercent + bonus >= 75.0,
            planeset, out double before, out double after, out int padsReopened, out _, out int planesAdded);
        return new ConvoyDeliveryResult(true, _airfields[afIdx].AirfieldId, before, after, padsReopened, planesAdded);
    }

    /// <summary>Applies airfield infrastructure damage while enforcing rear strategic readiness floors (&gt;= 50%).</summary>
    public bool ApplyAirfieldDamage(
        string airfieldId, double damageDeltaPercent, CoalitionPlaneset? planeset = null, bool damageEwr = false)
    {
        int afIdx = FindAirfieldIndex(airfieldId);
        if (afIdx < 0 || !double.IsFinite(damageDeltaPercent) || damageDeltaPercent < 0.0) return false;
        ref AirfieldLogisticsState af = ref _airfields[afIdx];
        af.ReadinessPercent = DeterministicMath.Clamp(af.ReadinessPercent - damageDeltaPercent, af.MinReadinessFloorPercent, 100.0);
        if (damageEwr) af.EwrDamaged = true;
        UpdateAirfieldDerivedState(afIdx, planeset);
        LogisticsDirty = true;
        return true;
    }

    public bool SetAirfieldReadiness(
        string airfieldId, double readinessPercent, CoalitionPlaneset? planeset = null, bool? ewrDamaged = null)
    {
        int afIdx = FindAirfieldIndex(airfieldId);
        if (afIdx < 0 || !double.IsFinite(readinessPercent)) return false;
        ref AirfieldLogisticsState af = ref _airfields[afIdx];
        af.ReadinessPercent = DeterministicMath.Clamp(readinessPercent, af.MinReadinessFloorPercent, 100.0);
        if (ewrDamaged.HasValue) af.EwrDamaged = ewrDamaged.Value;
        UpdateAirfieldDerivedState(afIdx, planeset);
        LogisticsDirty = true;
        return true;
    }

    /// <summary>Applies immediate resupply/repair credit (used by transport sorties and surviving supply convoys).</summary>
    public bool ApplyAirfieldResupply(
        string airfieldId,
        double readinessGainPercent,
        int scarcePlaneDelta,
        bool repairEwr,
        CoalitionPlaneset? planeset,
        out double readinessBefore,
        out double readinessAfter,
        out int padsReopened,
        out bool ewrWasRepaired,
        out int scarcePlanesAdded)
    {
        readinessBefore = readinessAfter = 0.0;
        padsReopened = 0;
        ewrWasRepaired = false;
        scarcePlanesAdded = 0;
        int afIdx = FindAirfieldIndex(airfieldId);
        if (afIdx < 0) return false;

        ref AirfieldLogisticsState af = ref _airfields[afIdx];
        readinessBefore = af.ReadinessPercent;
        int padsBefore = af.ClosedPadCount;
        double gain = double.IsFinite(readinessGainPercent) ? DeterministicMath.Max(0.0, readinessGainPercent) : 0.0;
        af.ReadinessPercent = DeterministicMath.Clamp(af.ReadinessPercent + gain, af.MinReadinessFloorPercent, 100.0);
        readinessAfter = af.ReadinessPercent;
        _manualClosedPadFloor[afIdx] = 0;

        if (repairEwr && af.EwrDamaged)
        {
            af.EwrDamaged = false;
            ewrWasRepaired = true;
            RestoreAirfieldEwrTargets(af.AirfieldId);
        }

        if (planeset is not null && scarcePlaneDelta > 0)
            scarcePlanesAdded = planeset.ReplenishScarcePlanes(afIdx, scarcePlaneDelta);

        UpdateAirfieldDerivedState(afIdx, planeset);
        padsReopened = padsBefore > af.ClosedPadCount ? padsBefore - af.ClosedPadCount : 0;
        LogisticsDirty = true;
        return true;
    }

    public bool RestoreLinkState(
        string linkId, LogisticsCutKind cutKind, double repairRemainingSeconds, double throughput01, double sourceHealth01)
    {
        int idx = FindLinkIndex(linkId);
        if (idx < 0) return false;
        ref LogisticsLinkRuntimeState l = ref _links[idx];
        l.CutKind = cutKind <= LogisticsCutKind.RailCut ? cutKind : LogisticsCutKind.None;
        l.RepairRemainingSeconds = l.CutKind == LogisticsCutKind.None || !double.IsFinite(repairRemainingSeconds)
            ? 0.0
            : DeterministicMath.Clamp(repairRemainingSeconds, 0.0, 86_400.0);
        l.SourceHealth01 = double.IsFinite(sourceHealth01) ? DeterministicMath.Clamp(sourceHealth01, 0.0, 1.0) : 1.0;
        l.Throughput01 = double.IsFinite(throughput01) ? DeterministicMath.Clamp(throughput01, 0.0, 1.0) : 1.0;
        RecomputeSupplyAndAirfields(0.0, null);
        LogisticsDirty = true;
        return true;
    }

    public bool RestoreAirfieldState(
        string airfieldId, double readinessPercent, int damagedPadCount, bool ewrDamaged, CoalitionPlaneset? planeset = null)
    {
        int afIdx = FindAirfieldIndex(airfieldId);
        if (afIdx < 0) return false;
        ref AirfieldLogisticsState af = ref _airfields[afIdx];
        double clamped = double.IsFinite(readinessPercent)
            ? DeterministicMath.Clamp(readinessPercent, af.MinReadinessFloorPercent, 100.0)
            : 100.0;
        af.ReadinessPercent = clamped;
        af.EwrDamaged = ewrDamaged;
        int clampedDamaged = damagedPadCount < 0 ? 0 : (damagedPadCount > af.TotalPadCount ? af.TotalPadCount : damagedPadCount);
        int computedPads = ComputeClosedPads(af.ReadinessPercent, af.TotalPadCount);
        _manualClosedPadFloor[afIdx] = clampedDamaged > computedPads ? clampedDamaged : 0;
        UpdateAirfieldDerivedState(afIdx, planeset);
        LogisticsDirty = true;
        return true;
    }

    public bool RestoreTargetPersistence(
        string targetId, double health01, bool destroyed, ulong facilityComponentMask,
        ulong bridgeSpanMask, bool railCut, double ewrRadarHealth)
    {
        int tIdx = FindTargetIndex(targetId);
        if (tIdx < 0) return false;
        double clamped = double.IsFinite(health01) ? DeterministicMath.Clamp(health01, 0.0, 1.0) : 1.0;
        ref TargetPersistenceState tp = ref _targets[tIdx];
        tp.Health01 = destroyed ? 0.0 : clamped;
        tp.Destroyed = destroyed || clamped <= 0.05;
        tp.FacilityComponentMask = facilityComponentMask;
        tp.BridgeSpanMask = bridgeSpanMask;
        tp.RailCut = railCut;
        tp.EwrRadarHealth = double.IsFinite(ewrRadarHealth) ? DeterministicMath.Clamp(ewrRadarHealth, 0.0, 1.0) : 0.0;
        _lastSyncedTargetHealth[tIdx] = tp.Health01;
        LogisticsDirty = true;
        return true;
    }

    /// <summary>Synchronizes coalition supply elasticities and changed static target damage from the director (0 B/tick).</summary>
    public void SyncFromDirector(OnlineMissionDirector director)
    {
        ArgumentNullException.ThrowIfNull(director);
        for (int c = 0; c < _coalitionElasticity.Length; c++)
            _coalitionElasticity[c] = director.GetCoalitionSupplyElasticity(c);

        ReadOnlySpan<StaticTargetState> dirTargets = director.StaticTargets;
        int count = dirTargets.Length < _targets.Length ? dirTargets.Length : _targets.Length;
        for (int t = 0; t < count; t++)
        {
            double curHealth = dirTargets[t].Health;
            double prevHealth = _lastSyncedTargetHealth[t];
            if (curHealth == prevHealth) continue;
            _lastSyncedTargetHealth[t] = curHealth;

            ref TargetPersistenceState tp = ref _targets[t];
            tp.Health01 = curHealth;
            tp.Destroyed = dirTargets[t].Destroyed;

            // Any static target acting as a link source (depot, rail yard, or staging airfield infra) scales output proportionally.
            for (int i = 0; i < _links.Length; i++)
                if (_linkSourceTargetIndices[i] == t) _links[i].SourceHealth01 = curHealth;

            StaticTargetKind kind = dirTargets[t].Kind;
            if (kind == StaticTargetKind.Bridge && dirTargets[t].Destroyed && prevHealth > 0.05)
            {
                tp.BridgeSpanMask |= 1UL;
                for (int i = 0; i < _links.Length; i++)
                {
                    if (_linkBridgeTargetIndices[i] == t && _links[i].CutKind != LogisticsCutKind.BridgeCut)
                    {
                        _links[i].CutKind = LogisticsCutKind.BridgeCut;
                        _links[i].RepairRemainingSeconds = _links[i].RepairSeconds;
                    }
                }
            }
            else if (kind == StaticTargetKind.AirfieldInfra && curHealth < prevHealth)
            {
                int afIdx = _operation.FindAirfieldIndex(_operation.StaticTargets[t].AirfieldId);
                if (afIdx >= 0)
                {
                    double deltaPct = (prevHealth - curHealth) * 100.0;
                    _airfields[afIdx].ReadinessPercent = DeterministicMath.Clamp(
                        _airfields[afIdx].ReadinessPercent - deltaPct, _airfields[afIdx].MinReadinessFloorPercent, 100.0);
                }
            }
            else if (kind == StaticTargetKind.AaaRadar)
            {
                tp.EwrRadarHealth = curHealth;
                MarkAirfieldEwrFromTarget(t, curHealth < 0.5);
            }
        }
    }

    /// <summary>Advances engineer repair timers, link throughput, passive airfield repair, and planeset multipliers (0 B/tick).</summary>
    public void Tick(double dt, CoalitionPlaneset? planeset = null, OnlineMissionDirector? director = null)
    {
        if (dt < 0.0 || !double.IsFinite(dt)) return;
        if (director is not null) SyncFromDirector(director);

        for (int i = 0; i < _links.Length; i++)
        {
            ref LogisticsLinkRuntimeState l = ref _links[i];
            if (l.CutKind != LogisticsCutKind.None && dt > 0.0)
            {
                l.RepairRemainingSeconds -= dt;
                if (l.RepairRemainingSeconds <= 0.0)
                {
                    l.RepairRemainingSeconds = 0.0;
                    l.CutKind = LogisticsCutKind.None;
                    int brIdx = _linkBridgeTargetIndices[i];
                    if (brIdx >= 0) _targets[brIdx].BridgeSpanMask = 0UL;
                    int srcIdx = _linkSourceTargetIndices[i];
                    if (srcIdx >= 0) _targets[srcIdx].RailCut = false;
                }
            }

            if (l.ConvoyEnRouteRemainingSeconds > 0.0 && dt > 0.0)
            {
                l.ConvoyEnRouteRemainingSeconds -= dt;
                if (l.ConvoyEnRouteRemainingSeconds < 0.0) l.ConvoyEnRouteRemainingSeconds = 0.0;
            }
        }

        RecomputeSupplyAndAirfields(dt, planeset);
    }

    /// <summary>Builds a wire-ready <see cref="OnlineLogisticsStatePacket"/> (packet type 53) snapshot.</summary>
    public OnlineLogisticsStatePacket BuildLogisticsPacket(
        OnlineMissionDirector director, OnlineTransportModel? transport = null)
    {
        ArgumentNullException.ThrowIfNull(director);
        var afOut = new OnlineLogisticsAirfield[_airfields.Length];
        for (int a = 0; a < _airfields.Length; a++)
        {
            ref readonly AirfieldLogisticsState af = ref _airfields[a];
            byte rPct = (byte)DeterministicMath.Floor(DeterministicMath.Clamp(af.ReadinessPercent, 0.0, 100.0) + 0.5);
            bool needs = af.ReadinessPercent < 99.5 || af.EwrDamaged || director.Planeset.HasScarcePlaneDeficit(a);
            afOut[a] = new OnlineLogisticsAirfield(
                af.AirfieldId, rPct, (byte)af.ClosedPadCount, (byte)af.TotalPadCount,
                af.IncomingSupplyRatePerMin, needs);
        }

        var linkOut = new OnlineLogisticsLinkState[_links.Length];
        for (int i = 0; i < _links.Length; i++)
        {
            ref readonly LogisticsLinkRuntimeState l = ref _links[i];
            byte tpPct = (byte)DeterministicMath.Floor(DeterministicMath.Clamp(l.Throughput01, 0.0, 1.0) * 100.0 + 0.5);
            linkOut[i] = new OnlineLogisticsLinkState(
                l.Id, l.Coalition, l.CorridorKind, l.Status, tpPct, l.RepairRemainingSeconds,
                l.FromLat, l.FromLon, l.ToLat, l.ToLon);
        }

        ReadOnlySpan<SectorControlState> sectors = director.Sectors;
        var secOut = new OnlineLogisticsSectorState[sectors.Length];
        for (int s = 0; s < sectors.Length; s++)
        {
            byte gPct = (byte)DeterministicMath.Floor(DeterministicMath.Clamp(sectors[s].GarrisonStrengthPercent, 0.0, 100.0) + 0.5);
            bool droppable = transport is not null
                ? transport.IsSectorParatroopDroppable(director, s)
                : sectors[s].GarrisonStrengthPercent <= OnlineTransportModel.MaxParatroopSectorGarrisonPercent + 1e-9;
            int chutes = transport?.GetActiveChuteCount(s) ?? 0;
            byte clampedChutes = chutes > 255 ? (byte)255 : (byte)(chutes < 0 ? 0 : chutes);
            secOut[s] = new OnlineLogisticsSectorState(sectors[s].Id, gPct, droppable, clampedChutes);
        }

        return new OnlineLogisticsStatePacket(
            director.CampaignMode, director.CycleNumber, director.CurrentMissionDate.ToIsoString(),
            afOut, linkOut, secOut);
    }

    private void RecomputeSupplyAndAirfields(double dt, CoalitionPlaneset? planeset)
    {
        for (int a = 0; a < _airfields.Length; a++)
        {
            _airfields[a].IncomingSupplyRatePerMin = 0.0;
            _airfields[a].NominalSupplyRatePerMin = 0.0;
        }

        for (int i = 0; i < _links.Length; i++)
        {
            ref LogisticsLinkRuntimeState l = ref _links[i];
            double elasticity = l.CoalitionIndex >= 0 && l.CoalitionIndex < _coalitionElasticity.Length
                ? _coalitionElasticity[l.CoalitionIndex]
                : 1.0;

            if (l.CutKind == LogisticsCutKind.BridgeCut)
            {
                l.Throughput01 = 0.0;
                l.EffectiveRatePerMinute = 0.0;
                l.Status = LogisticsLinkStatus.BridgeCut;
            }
            else if (l.CutKind == LogisticsCutKind.RailCut)
            {
                l.Throughput01 = 0.0;
                l.EffectiveRatePerMinute = 0.0;
                l.Status = LogisticsLinkStatus.RailCut;
            }
            else
            {
                l.Throughput01 = DeterministicMath.Clamp(l.SourceHealth01, 0.0, 1.0);
                l.EffectiveRatePerMinute = l.NominalRatePerMinute * l.Throughput01 * elasticity;
                l.Status = l.SourceHealth01 < 0.99
                    ? LogisticsLinkStatus.DepotDamaged
                    : (l.ConvoyEnRouteRemainingSeconds > 0.0 ? LogisticsLinkStatus.ConvoyEnRoute : LogisticsLinkStatus.Intact);
            }

            if (l.Status != _lastLinkStatuses[i])
            {
                _lastLinkStatuses[i] = l.Status;
                LogisticsDirty = true;
            }

            int[] targets = _linkTargetAirfieldIndices[i];
            for (int k = 0; k < targets.Length; k++)
            {
                int afIdx = targets[k];
                int afOwnerCol = planeset is not null
                    ? planeset.GetAirfieldCoalitionIndex(afIdx)
                    : _operation.FindCoalitionIndex(_operation.Airfields[afIdx].Coalition);
                if (afOwnerCol != l.CoalitionIndex) continue;
                _airfields[afIdx].NominalSupplyRatePerMin += l.NominalRatePerMinute;
                _airfields[afIdx].IncomingSupplyRatePerMin += l.EffectiveRatePerMinute;
            }
        }

        for (int a = 0; a < _airfields.Length; a++)
        {
            ref AirfieldLogisticsState af = ref _airfields[a];
            if (dt > 0.0 && af.IncomingSupplyRatePerMin > 0.0 && af.ReadinessPercent < 100.0)
            {
                double repairDelta = PassiveRepairPerSupplyUnitPerSecond * af.IncomingSupplyRatePerMin * dt;
                af.ReadinessPercent = DeterministicMath.Clamp(af.ReadinessPercent + repairDelta, af.MinReadinessFloorPercent, 100.0);
                if (af.ReadinessPercent >= 99.999) _manualClosedPadFloor[a] = 0;
            }
            else if (af.ReadinessPercent < af.MinReadinessFloorPercent)
            {
                af.ReadinessPercent = af.MinReadinessFloorPercent;
            }

            UpdateAirfieldDerivedState(a, planeset);
        }
    }

    private void UpdateAirfieldDerivedState(int afIdx, CoalitionPlaneset? planeset)
    {
        ref AirfieldLogisticsState af = ref _airfields[afIdx];
        int computed = ComputeClosedPads(af.ReadinessPercent, af.TotalPadCount);
        int manualFloor = _manualClosedPadFloor[afIdx];
        if (manualFloor > af.TotalPadCount) manualFloor = af.TotalPadCount;
        af.ClosedPadCount = manualFloor > computed ? manualFloor : computed;

        double supplyRatio = af.NominalSupplyRatePerMin > 1e-6
            ? DeterministicMath.Clamp(af.IncomingSupplyRatePerMin / af.NominalSupplyRatePerMin, 0.0, 2.0)
            : 1.0;
        double readinessFactor = DeterministicMath.Clamp(af.ReadinessPercent / 100.0, 0.25, 1.0);
        af.ReplenishMultiplier = supplyRatio * readinessFactor;
        af.NeedsResupply = af.ReadinessPercent < 99.5 || af.EwrDamaged
            || (planeset is not null && planeset.HasScarcePlaneDeficit(afIdx));

        planeset?.SetAirfieldSupplyState(afIdx, af.ReadinessPercent, af.ReplenishMultiplier, af.ClosedPadCount);

        int rInt = (int)DeterministicMath.Floor(af.ReadinessPercent + 0.5);
        if (rInt != _lastAirfieldReadinessInt[afIdx] || af.ClosedPadCount != _lastAirfieldClosedPads[afIdx])
        {
            _lastAirfieldReadinessInt[afIdx] = rInt;
            _lastAirfieldClosedPads[afIdx] = af.ClosedPadCount;
            LogisticsDirty = true;
        }
    }

    private static int ComputeClosedPads(double readinessPercent, int totalPads)
    {
        if (totalPads <= 0 || readinessPercent >= PadClosureThresholdPercent) return 0;
        double deficit01 = DeterministicMath.Clamp((PadClosureThresholdPercent - readinessPercent) / PadClosureThresholdPercent, 0.0, 1.0);
        int closed = 1 + (int)DeterministicMath.Floor(deficit01 * (totalPads - 1));
        return closed > totalPads ? totalPads : closed;
    }

    private void MarkAirfieldEwrFromTarget(int targetIndex, bool damaged)
    {
        string afId = _operation.StaticTargets[targetIndex].AirfieldId;
        if (afId.Length > 0)
        {
            int afIdx = _operation.FindAirfieldIndex(afId);
            if (afIdx >= 0) _airfields[afIdx].EwrDamaged = damaged;
            return;
        }

        string secId = _operation.StaticTargets[targetIndex].SectorId;
        if (secId.Length == 0) return;
        int secIdx = _operation.FindSectorIndex(secId);
        if (secIdx < 0) return;
        string[] secAfs = _operation.Sectors[secIdx].AirfieldIds;
        for (int i = 0; i < secAfs.Length; i++)
        {
            int afIdx = _operation.FindAirfieldIndex(secAfs[i]);
            if (afIdx >= 0) _airfields[afIdx].EwrDamaged = damaged;
        }
    }

    private void RestoreAirfieldEwrTargets(string airfieldId)
    {
        for (int t = 0; t < _operation.StaticTargets.Length; t++)
        {
            if (_operation.StaticTargets[t].Kind != StaticTargetKind.AaaRadar) continue;
            if (string.Equals(_operation.StaticTargets[t].AirfieldId, airfieldId, StringComparison.OrdinalIgnoreCase))
            {
                _targets[t].EwrRadarHealth = 1.0;
                _targets[t].Health01 = 1.0;
                _targets[t].Destroyed = false;
            }
        }
    }

    private static void ResolveLinkEndpoints(
        OperationDefinition op, SpawnSlotManager? spawnSlots,
        int sourceTargetIdx, int bridgeTargetIdx, int[] targetAirfields, int coalitionIndex,
        out double fromLat, out double fromLon, out double toLat, out double toLon)
    {
        toLat = op.AoBounds.CenterLat;
        toLon = op.AoBounds.CenterLon;
        if (targetAirfields.Length > 0)
        {
            if (spawnSlots is not null) (toLat, toLon, _) = spawnSlots.GetAirfieldCenter(targetAirfields[0]);
            else ResolveAirfieldFallbackLatLon(op, targetAirfields[0], out toLat, out toLon);
        }

        if (sourceTargetIdx >= 0)
        {
            fromLat = op.StaticTargets[sourceTargetIdx].Lat;
            fromLon = op.StaticTargets[sourceTargetIdx].Lon;
            return;
        }

        if (bridgeTargetIdx >= 0)
        {
            fromLat = op.StaticTargets[bridgeTargetIdx].Lat;
            fromLon = op.StaticTargets[bridgeTargetIdx].Lon;
            return;
        }

        for (int a = 0; a < op.Airfields.Length; a++)
        {
            if (op.FindCoalitionIndex(op.Airfields[a].Coalition) != coalitionIndex) continue;
            if (op.Airfields[a].Tier == AirfieldTier.Strategic)
            {
                if (spawnSlots is not null) (fromLat, fromLon, _) = spawnSlots.GetAirfieldCenter(a);
                else ResolveAirfieldFallbackLatLon(op, a, out fromLat, out fromLon);
                return;
            }
        }

        fromLat = op.AoBounds.CenterLat;
        fromLon = op.AoBounds.CenterLon;
    }

    private static void ResolveAirfieldFallbackLatLon(OperationDefinition op, int afIdx, out double lat, out double lon)
    {
        string afId = op.Airfields[afIdx].AirfieldId;
        for (int s = 0; s < op.Sectors.Length; s++)
        {
            string[] ids = op.Sectors[s].AirfieldIds;
            for (int k = 0; k < ids.Length; k++)
            {
                if (string.Equals(ids[k], afId, StringComparison.OrdinalIgnoreCase))
                {
                    lat = op.Sectors[s].Lat;
                    lon = op.Sectors[s].Lon;
                    return;
                }
            }
        }

        lat = op.AoBounds.CenterLat;
        lon = op.AoBounds.CenterLon;
    }
}
