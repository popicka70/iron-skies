using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Online;

/// <summary>Spawn location type chosen by a player in the Ready Room.</summary>
public enum SpawnKind : byte
{
    ApronPad = 0,
    RunwayThreshold = 1,
    AirSpawnGate = 2,
}

/// <summary>Structured reason returned when a coalition change or sortie spawn is rejected.</summary>
public enum SortieRejectReason : byte
{
    None = 0,
    MissionInDebrief = 1,
    InvalidRequest = 2,
    CoalitionNotSelected = 3,
    UnknownCoalition = 4,
    CoalitionImbalanced = 5,
    SideSwitchCooldown = 6,
    UnknownAirfield = 7,
    WrongCoalition = 8,
    AirfieldClosed = 9,
    SpawnModeNotAllowed = 10,
    AircraftNotInPlaneset = 11,
    LoadoutNotAllowed = 12,
    OutOfStock = 13,
    NoSpawnSlotAvailable = 14,
    AlreadyInFlight = 15,
    InvalidFuelOrConvergence = 16,
    CoalitionAiOnly = 17,
}

/// <summary>Read-only stock snapshot for one aircraft entry at an operation airfield.</summary>
public readonly record struct PlaneStockSnapshot(
    string AircraftId,
    int MaxStock,
    int AvailableStock,
    double ReplenishSeconds,
    double ReplenishAccumulator);

/// <summary>
/// Live per-operation coalition membership, soft imbalance cap, side-switch cooldown,
/// airfield planeset/loadout validation, finite replenishing stock pools, and RTB airframe
/// restoration (ADR-0063 / Spec 0127). <see cref="Tick"/> performs zero allocations.
/// </summary>
public sealed class CoalitionPlaneset
{
    public const int DefaultMaxImbalance = 3;
    public const double DefaultSideSwitchCooldownSeconds = 900.0;

    private struct AirfieldRuntimeState
    {
        public int CoalitionIndex;
        public int StockStartIndex;
        public int StockCount;
        public double DamageFraction;
        public bool Operational;
        public double ReplenishRateMultiplier;
        public int ClosedPadCount;
    }

    private struct PlaneStockSlot
    {
        public int AirfieldIndex;
        public int LocalPlaneIndex;
        public int MaxStock;
        public int AvailableStock;
        public double ReplenishSeconds;
        public double ReplenishAccumulator;
    }

    private readonly record struct PeerMembership(long PeerId, string IdentityKey, int CoalitionIndex);
    private readonly record struct IdentityCooldown(int LastCoalitionIndex, double LockedUntilSeconds);

    private readonly OperationDefinition _operation;
    private readonly int[] _coalitionCounts;
    private readonly AirfieldRuntimeState[] _airfields;
    private readonly PlaneStockSlot[] _stocks;
    private readonly Dictionary<long, PeerMembership> _peers = new();
    private readonly Dictionary<string, IdentityCooldown> _identityCooldowns = new(StringComparer.Ordinal);
    private double _elapsedSeconds;
    private OnlinePlayMode _playMode = OnlinePlayMode.Competitive;
    private int _coopPlayerCoalitionIndex = -1;

    public CoalitionPlaneset(
        OperationDefinition operation,
        int maxImbalance = DefaultMaxImbalance,
        double sideSwitchCooldownSeconds = DefaultSideSwitchCooldownSeconds,
        OnlinePlayMode? playModeOverride = null,
        string? coopCoalitionOverride = null)
    {
        _operation = operation ?? throw new ArgumentNullException(nameof(operation));
        OperationDefinition.Validate(operation);
        MaxImbalance = maxImbalance;
        SideSwitchCooldownSeconds = DeterministicMath.Max(0.0, sideSwitchCooldownSeconds);

        _coalitionCounts = new int[operation.Coalitions.Length];
        _airfields = new AirfieldRuntimeState[operation.Airfields.Length];

        int totalStocks = 0;
        for (int a = 0; a < operation.Airfields.Length; a++)
        {
            totalStocks += operation.Airfields[a].Planeset.Length;
        }

        _stocks = new PlaneStockSlot[totalStocks];
        int cursor = 0;
        for (int a = 0; a < operation.Airfields.Length; a++)
        {
            OperationAirfieldDef af = operation.Airfields[a];
            int cIdx = operation.FindCoalitionIndex(af.Coalition);
            _airfields[a] = new AirfieldRuntimeState
            {
                CoalitionIndex = cIdx,
                StockStartIndex = cursor,
                StockCount = af.Planeset.Length,
                DamageFraction = 0.0,
                Operational = true,
                ReplenishRateMultiplier = 1.0,
            };

            for (int p = 0; p < af.Planeset.Length; p++)
            {
                OperationPlaneEntry entry = af.Planeset[p];
                _stocks[cursor++] = new PlaneStockSlot
                {
                    AirfieldIndex = a,
                    LocalPlaneIndex = p,
                    MaxStock = entry.MaxStock,
                    AvailableStock = entry.MaxStock,
                    ReplenishSeconds = entry.ReplenishSeconds,
                    ReplenishAccumulator = 0.0,
                };
            }
        }

        OnlinePlayMode initialMode = playModeOverride ?? operation.DefaultPlayMode;
        string initialCoop = !string.IsNullOrWhiteSpace(coopCoalitionOverride)
            ? coopCoalitionOverride
            : operation.DefaultCoopCoalition;
        if (!SetPlayMode(initialMode, initialCoop))
        {
            SetPlayMode(initialMode, operation.ResolveEffectiveCoopCoalition());
        }
    }

    public OperationDefinition Operation => _operation;
    public int MaxImbalance { get; }
    public double SideSwitchCooldownSeconds { get; }
    public double ElapsedSeconds => _elapsedSeconds;
    public OnlinePlayMode PlayMode => _playMode;
    public int CoopPlayerCoalitionIndex => _coopPlayerCoalitionIndex;
    public string CoopPlayerCoalitionId =>
        _playMode == OnlinePlayMode.Coop
        && _coopPlayerCoalitionIndex >= 0
        && _coopPlayerCoalitionIndex < _operation.Coalitions.Length
            ? _operation.Coalitions[_coopPlayerCoalitionIndex].Id
            : string.Empty;

    public bool IsCoalitionAiOnly(int coalitionIndex) =>
        _playMode == OnlinePlayMode.Coop
        && coalitionIndex >= 0
        && coalitionIndex < _operation.Coalitions.Length
        && coalitionIndex != _coopPlayerCoalitionIndex;

    public bool IsCoalitionAiOnly(string? coalitionId) =>
        IsCoalitionAiOnly(_operation.FindCoalitionIndex(coalitionId));

    /// <summary>
    /// Switches between <see cref="OnlinePlayMode.Competitive"/> (PvP) and <see cref="OnlinePlayMode.Coop"/>
    /// (all human players united on one coalition vs AI). Peers on coalitions that become AI-only are
    /// cleanly unassigned and freed from side-switch cooldown so they can immediately join the Co-op side.
    /// </summary>
    public bool SetPlayMode(OnlinePlayMode mode, string? coopPlayerCoalitionId = null)
    {
        if (mode == OnlinePlayMode.Coop)
        {
            int targetIdx;
            if (!string.IsNullOrWhiteSpace(coopPlayerCoalitionId))
            {
                targetIdx = _operation.FindCoalitionIndex(coopPlayerCoalitionId);
                if (targetIdx < 0) return false;
            }
            else
            {
                targetIdx = _operation.FindCoalitionIndex(_operation.ResolveEffectiveCoopCoalition());
                if (targetIdx < 0) return false;
            }

            bool modeChanged = _playMode != OnlinePlayMode.Coop || _coopPlayerCoalitionIndex != targetIdx;
            _playMode = OnlinePlayMode.Coop;
            _coopPlayerCoalitionIndex = targetIdx;

            if (modeChanged)
            {
                _identityCooldowns.Clear();
            }

            if (_peers.Count > 0)
            {
                var toEvict = new List<PeerMembership>();
                foreach (PeerMembership m in _peers.Values)
                {
                    if (m.CoalitionIndex != targetIdx) toEvict.Add(m);
                }

                for (int i = 0; i < toEvict.Count; i++)
                {
                    PeerMembership m = toEvict[i];
                    if (m.CoalitionIndex >= 0 && m.CoalitionIndex < _coalitionCounts.Length)
                    {
                        _coalitionCounts[m.CoalitionIndex]--;
                    }

                    _peers.Remove(m.PeerId);
                    _identityCooldowns.Remove(m.IdentityKey);
                }
            }

            return true;
        }

        bool leavingCoop = _playMode != OnlinePlayMode.Competitive || _coopPlayerCoalitionIndex != -1;
        _playMode = OnlinePlayMode.Competitive;
        _coopPlayerCoalitionIndex = -1;
        if (leavingCoop)
        {
            // Players who were restricted to a single Co-op coalition must be able to split
            // immediately across both sides once Competitive (PvP) mode is unlocked.
            _identityCooldowns.Clear();
        }

        return true;
    }

    public int GetCoalitionPlayerCount(int coalitionIndex) =>
        coalitionIndex >= 0 && coalitionIndex < _coalitionCounts.Length ? _coalitionCounts[coalitionIndex] : 0;

    public int GetCoalitionPlayerCount(string coalitionId) =>
        GetCoalitionPlayerCount(_operation.FindCoalitionIndex(coalitionId));

    public int GetPeerCoalitionIndex(long peerId) =>
        _peers.TryGetValue(peerId, out PeerMembership m) ? m.CoalitionIndex : -1;

    public string GetPeerCoalitionId(long peerId)
    {
        int idx = GetPeerCoalitionIndex(peerId);
        return idx >= 0 ? _operation.Coalitions[idx].Id : string.Empty;
    }

    public double GetSideSwitchCooldownRemaining(string? identityKey, string? targetCoalitionId = null)
    {
        if (SideSwitchCooldownSeconds <= 0.0 || string.IsNullOrWhiteSpace(identityKey))
        {
            return 0.0;
        }

        if (!_identityCooldowns.TryGetValue(identityKey.Trim(), out IdentityCooldown cd))
        {
            return 0.0;
        }

        if (!string.IsNullOrWhiteSpace(targetCoalitionId))
        {
            int targetIdx = _operation.FindCoalitionIndex(targetCoalitionId);
            if (targetIdx == cd.LastCoalitionIndex)
            {
                return 0.0;
            }
        }

        return DeterministicMath.Max(0.0, cd.LockedUntilSeconds - _elapsedSeconds);
    }

    public bool SelectCoalition(
        long peerId,
        string? identityKey,
        string? coalitionId,
        out SortieRejectReason rejectReason,
        out double cooldownRemainingSeconds)
    {
        cooldownRemainingSeconds = 0.0;
        int targetIndex = _operation.FindCoalitionIndex(coalitionId);
        if (targetIndex < 0)
        {
            rejectReason = SortieRejectReason.UnknownCoalition;
            return false;
        }

        if (_playMode == OnlinePlayMode.Coop && targetIndex != _coopPlayerCoalitionIndex)
        {
            rejectReason = SortieRejectReason.CoalitionAiOnly;
            return false;
        }

        string key = NormalizeIdentityKey(peerId, identityKey);
        int currentIndex = _peers.TryGetValue(peerId, out PeerMembership existing)
            ? existing.CoalitionIndex
            : -1;
        if (currentIndex == targetIndex)
        {
            rejectReason = SortieRejectReason.None;
            return true;
        }

        bool hadCooldown = _identityCooldowns.TryGetValue(key, out IdentityCooldown cd);
        if (SideSwitchCooldownSeconds > 0.0
            && hadCooldown
            && cd.LastCoalitionIndex >= 0
            && cd.LastCoalitionIndex != targetIndex
            && _elapsedSeconds < cd.LockedUntilSeconds)
        {
            cooldownRemainingSeconds = cd.LockedUntilSeconds - _elapsedSeconds;
            rejectReason = SortieRejectReason.SideSwitchCooldown;
            return false;
        }

        if (_playMode == OnlinePlayMode.Competitive && MaxImbalance > 0)
        {
            int postTarget = _coalitionCounts[targetIndex] + 1;
            int minOther = int.MaxValue;
            for (int c = 0; c < _coalitionCounts.Length; c++)
            {
                if (c == targetIndex)
                {
                    continue;
                }

                int postOther = _coalitionCounts[c] - (currentIndex == c ? 1 : 0);
                if (postOther < minOther)
                {
                    minOther = postOther;
                }
            }

            if (minOther != int.MaxValue && postTarget - minOther > MaxImbalance)
            {
                rejectReason = SortieRejectReason.CoalitionImbalanced;
                return false;
            }
        }

        if (currentIndex >= 0)
        {
            _coalitionCounts[currentIndex]--;
        }

        _coalitionCounts[targetIndex]++;
        _peers[peerId] = new PeerMembership(peerId, key, targetIndex);
        if (!hadCooldown || cd.LastCoalitionIndex != targetIndex)
        {
            _identityCooldowns[key] = new IdentityCooldown(targetIndex, _elapsedSeconds + SideSwitchCooldownSeconds);
        }

        rejectReason = SortieRejectReason.None;
        return true;
    }

    public void RemovePeer(long peerId)
    {
        if (!_peers.TryGetValue(peerId, out PeerMembership existing))
        {
            return;
        }

        if (existing.CoalitionIndex >= 0 && existing.CoalitionIndex < _coalitionCounts.Length)
        {
            _coalitionCounts[existing.CoalitionIndex]--;
        }

        _peers.Remove(peerId);
    }

    public bool IsAirfieldOperational(int airfieldIndex) =>
        airfieldIndex >= 0 && airfieldIndex < _airfields.Length && _airfields[airfieldIndex].Operational;

    public int GetAirfieldCoalitionIndex(int airfieldIndex) =>
        airfieldIndex >= 0 && airfieldIndex < _airfields.Length ? _airfields[airfieldIndex].CoalitionIndex : -1;

    public string GetAirfieldCoalitionId(int airfieldIndex)
    {
        int cIdx = GetAirfieldCoalitionIndex(airfieldIndex);
        return cIdx >= 0 && cIdx < _operation.Coalitions.Length ? _operation.Coalitions[cIdx].Id : string.Empty;
    }

    public int GetAirfieldClosedPadCount(int airfieldIndex) =>
        airfieldIndex >= 0 && airfieldIndex < _airfields.Length ? _airfields[airfieldIndex].ClosedPadCount : 0;

    public double GetAirfieldReplenishRateMultiplier(int airfieldIndex) =>
        airfieldIndex >= 0 && airfieldIndex < _airfields.Length ? _airfields[airfieldIndex].ReplenishRateMultiplier : 0.0;

    public bool SetAirfieldCoalition(string airfieldId, string newCoalitionId)
    {
        int afIdx = _operation.FindAirfieldIndex(airfieldId);
        int colIdx = _operation.FindCoalitionIndex(newCoalitionId);
        return SetAirfieldCoalition(afIdx, colIdx);
    }

    public bool SetAirfieldCoalition(int airfieldIndex, int newCoalitionIndex)
    {
        if (airfieldIndex < 0 || airfieldIndex >= _airfields.Length
            || newCoalitionIndex < 0 || newCoalitionIndex >= _operation.Coalitions.Length)
        {
            return false;
        }

        _airfields[airfieldIndex].CoalitionIndex = newCoalitionIndex;
        return true;
    }

    /// <summary>
    /// Updates an airfield's logistics-driven readiness, scarce-aircraft replenishment multiplier,
    /// and damaged-pad closure count (Spec 0129; 0 B/tick). Unlimited workhorse types (<c>MaxStock &lt; 0</c>)
    /// are never blocked by supply cuts.
    /// </summary>
    public void SetAirfieldSupplyState(
        int airfieldIndex,
        double readinessPercent,
        double replenishRateMultiplier,
        int closedPadCount = 0,
        bool? operationalOverride = null)
    {
        if (airfieldIndex < 0 || airfieldIndex >= _airfields.Length)
        {
            return;
        }

        double clampedReadiness = double.IsFinite(readinessPercent)
            ? DeterministicMath.Clamp(readinessPercent, 0.0, 100.0)
            : 0.0;
        double clampedMult = double.IsFinite(replenishRateMultiplier)
            ? DeterministicMath.Clamp(replenishRateMultiplier, 0.0, 4.0)
            : 0.0;
        double damageFraction = DeterministicMath.Clamp(1.0 - clampedReadiness / 100.0, 0.0, 1.0);

        ref AirfieldRuntimeState state = ref _airfields[airfieldIndex];
        state.DamageFraction = damageFraction;
        state.Operational = operationalOverride ?? (clampedReadiness > 5.0);
        state.ReplenishRateMultiplier = state.Operational ? clampedMult : 0.0;
        state.ClosedPadCount = closedPadCount < 0 ? 0 : closedPadCount;
    }

    public void SetAirfieldSupplyState(
        string airfieldId,
        double readinessPercent,
        double replenishRateMultiplier,
        int closedPadCount = 0,
        bool? operationalOverride = null) =>
        SetAirfieldSupplyState(
            _operation.FindAirfieldIndex(airfieldId),
            readinessPercent,
            replenishRateMultiplier,
            closedPadCount,
            operationalOverride);

    /// <summary>
    /// Replenishes up to <paramref name="deltaPerLimitedType"/> airframes into every finite scarce-plane
    /// pool (<c>MaxStock &gt; 0</c>) at the airfield. Unlimited workhorse planes (<c>MaxStock &lt; 0</c>)
    /// remain unlimited. Returns total airframes added across all finite slots.
    /// </summary>
    public int ReplenishScarcePlanes(int airfieldIndex, int deltaPerLimitedType)
    {
        if (airfieldIndex < 0 || airfieldIndex >= _airfields.Length || deltaPerLimitedType <= 0)
        {
            return 0;
        }

        ref readonly AirfieldRuntimeState af = ref _airfields[airfieldIndex];
        int added = 0;
        for (int i = 0; i < af.StockCount; i++)
        {
            ref PlaneStockSlot slot = ref _stocks[af.StockStartIndex + i];
            if (slot.MaxStock <= 0 || slot.AvailableStock >= slot.MaxStock)
            {
                continue;
            }

            int before = slot.AvailableStock;
            int next = before + deltaPerLimitedType;
            slot.AvailableStock = next > slot.MaxStock ? slot.MaxStock : next;
            added += slot.AvailableStock - before;
            if (slot.AvailableStock >= slot.MaxStock)
            {
                slot.ReplenishAccumulator = 0.0;
            }
        }

        return added;
    }

    public int ReplenishScarcePlanes(string airfieldId, int deltaPerLimitedType) =>
        ReplenishScarcePlanes(_operation.FindAirfieldIndex(airfieldId), deltaPerLimitedType);

    public bool HasScarcePlaneDeficit(int airfieldIndex)
    {
        if (airfieldIndex < 0 || airfieldIndex >= _airfields.Length)
        {
            return false;
        }

        ref readonly AirfieldRuntimeState af = ref _airfields[airfieldIndex];
        for (int i = 0; i < af.StockCount; i++)
        {
            ref readonly PlaneStockSlot slot = ref _stocks[af.StockStartIndex + i];
            if (slot.MaxStock > 0 && slot.AvailableStock < slot.MaxStock)
            {
                return true;
            }
        }

        return false;
    }

    public bool HasScarcePlaneDeficit(string airfieldId) =>
        HasScarcePlaneDeficit(_operation.FindAirfieldIndex(airfieldId));

    public bool SetPlaneStock(int airfieldIndex, int localPlaneIndex, int availableStock, double replenishAccumulator = 0.0)
    {
        if (airfieldIndex < 0 || airfieldIndex >= _airfields.Length)
        {
            return false;
        }

        ref readonly AirfieldRuntimeState af = ref _airfields[airfieldIndex];
        if (localPlaneIndex < 0 || localPlaneIndex >= af.StockCount)
        {
            return false;
        }

        ref PlaneStockSlot slot = ref _stocks[af.StockStartIndex + localPlaneIndex];
        if (slot.MaxStock <= 0)
        {
            return true;
        }

        int clamped = availableStock < 0 ? 0 : (availableStock > slot.MaxStock ? slot.MaxStock : availableStock);
        slot.AvailableStock = clamped;
        slot.ReplenishAccumulator = clamped >= slot.MaxStock || !double.IsFinite(replenishAccumulator) || replenishAccumulator < 0.0
            ? 0.0
            : replenishAccumulator;
        return true;
    }

    public bool SetPlaneStock(string airfieldId, string aircraftId, int availableStock, double replenishAccumulator = 0.0)
    {
        int afIdx = _operation.FindAirfieldIndex(airfieldId);
        if (afIdx < 0)
        {
            return false;
        }

        int localIdx = FindLocalPlaneIndex(_operation.Airfields[afIdx], aircraftId);
        return localIdx >= 0 && SetPlaneStock(afIdx, localIdx, availableStock, replenishAccumulator);
    }

    public byte GetAirfieldReadinessPercent(int airfieldIndex)
    {
        if (airfieldIndex < 0 || airfieldIndex >= _airfields.Length)
        {
            return 0;
        }

        ref readonly AirfieldRuntimeState af = ref _airfields[airfieldIndex];
        if (!af.Operational)
        {
            return 0;
        }

        double intact = DeterministicMath.Clamp(1.0 - af.DamageFraction, 0.0, 1.0);
        return (byte)DeterministicMath.Floor(intact * 100.0 + 0.5);
    }

    public void SetAirfieldDamage(string airfieldId, double damageFraction, bool? operationalOverride = null)
    {
        int idx = _operation.FindAirfieldIndex(airfieldId);
        if (idx < 0)
        {
            return;
        }

        double clamped = DeterministicMath.Clamp(damageFraction, 0.0, 1.0);
        ref AirfieldRuntimeState state = ref _airfields[idx];
        state.DamageFraction = clamped;
        state.Operational = operationalOverride ?? (clamped < 0.95);
        state.ReplenishRateMultiplier = state.Operational
            ? DeterministicMath.Clamp(1.0 - 0.75 * clamped, 0.25, 1.0)
            : 0.0;
    }

    public PlaneStockSnapshot GetPlaneStock(int airfieldIndex, int localPlaneIndex)
    {
        ref readonly AirfieldRuntimeState af = ref _airfields[airfieldIndex];
        ref readonly PlaneStockSlot slot = ref _stocks[af.StockStartIndex + localPlaneIndex];
        string aircraftId = _operation.Airfields[airfieldIndex].Planeset[localPlaneIndex].AircraftId;
        return new PlaneStockSnapshot(
            aircraftId, slot.MaxStock, slot.AvailableStock, slot.ReplenishSeconds, slot.ReplenishAccumulator);
    }

    public bool TryGetAvailableStock(string airfieldId, string aircraftId, out int availableStock)
    {
        availableStock = 0;
        int slotIdx = FindStockSlotIndex(airfieldId, aircraftId);
        if (slotIdx < 0)
        {
            return false;
        }

        availableStock = _stocks[slotIdx].AvailableStock;
        return true;
    }

    public SortieRejectReason ValidateSortie(
        long peerId,
        string airfieldId,
        SpawnKind spawnKind,
        string aircraftId,
        string? loadoutName,
        out int airfieldIndex,
        out int stockSlotIndex)
    {
        airfieldIndex = -1;
        stockSlotIndex = -1;

        int peerCoalition = GetPeerCoalitionIndex(peerId);
        if (peerCoalition < 0)
        {
            return SortieRejectReason.CoalitionNotSelected;
        }

        if (_playMode == OnlinePlayMode.Coop && peerCoalition != _coopPlayerCoalitionIndex)
        {
            return SortieRejectReason.CoalitionAiOnly;
        }

        airfieldIndex = _operation.FindAirfieldIndex(airfieldId);
        if (airfieldIndex < 0)
        {
            return SortieRejectReason.UnknownAirfield;
        }

        ref readonly AirfieldRuntimeState afState = ref _airfields[airfieldIndex];
        if (afState.CoalitionIndex != peerCoalition)
        {
            return SortieRejectReason.WrongCoalition;
        }

        if (!afState.Operational)
        {
            return SortieRejectReason.AirfieldClosed;
        }

        OperationAirfieldDef afDef = _operation.Airfields[airfieldIndex];
        if (!IsSpawnKindPermitted(afDef, spawnKind))
        {
            return SortieRejectReason.SpawnModeNotAllowed;
        }

        int localPlaneIndex = FindLocalPlaneIndex(afDef, aircraftId);
        if (localPlaneIndex < 0)
        {
            return SortieRejectReason.AircraftNotInPlaneset;
        }

        OperationPlaneEntry planeEntry = afDef.Planeset[localPlaneIndex];
        if (!planeEntry.IsLoadoutAllowed(loadoutName))
        {
            return SortieRejectReason.LoadoutNotAllowed;
        }

        stockSlotIndex = afState.StockStartIndex + localPlaneIndex;
        ref readonly PlaneStockSlot slot = ref _stocks[stockSlotIndex];
        if (slot.MaxStock > 0 && slot.AvailableStock <= 0)
        {
            return SortieRejectReason.OutOfStock;
        }

        return SortieRejectReason.None;
    }

    public bool TryConsumeStock(int stockSlotIndex)
    {
        if (stockSlotIndex < 0 || stockSlotIndex >= _stocks.Length)
        {
            return false;
        }

        ref PlaneStockSlot slot = ref _stocks[stockSlotIndex];
        if (slot.MaxStock < 0)
        {
            return true;
        }

        if (slot.AvailableStock <= 0)
        {
            return false;
        }

        slot.AvailableStock--;
        return true;
    }

    public void RollbackStock(int stockSlotIndex)
    {
        if (stockSlotIndex < 0 || stockSlotIndex >= _stocks.Length)
        {
            return;
        }

        ref PlaneStockSlot slot = ref _stocks[stockSlotIndex];
        if (slot.MaxStock > 0 && slot.AvailableStock < slot.MaxStock)
        {
            slot.AvailableStock++;
            if (slot.AvailableStock >= slot.MaxStock)
            {
                slot.ReplenishAccumulator = 0.0;
            }
        }
    }

    /// <summary>
    /// Credits a safely returned finite airframe immediately back to stock (preferring the
    /// friendly landing airfield if it carries the same finite pool, otherwise the origin base).
    /// Returns true if a finite pool was incremented.
    /// </summary>
    public bool CreditRtbAirframe(string originAirfieldId, string aircraftId, string? landingAirfieldId = null)
    {
        int originAf = _operation.FindAirfieldIndex(originAirfieldId);
        if (originAf < 0 || string.IsNullOrWhiteSpace(aircraftId))
        {
            return false;
        }

        int originCoalition = _airfields[originAf].CoalitionIndex;
        if (!string.IsNullOrWhiteSpace(landingAirfieldId))
        {
            int landingAf = _operation.FindAirfieldIndex(landingAirfieldId);
            if (landingAf >= 0 && _airfields[landingAf].CoalitionIndex == originCoalition)
            {
                if (TryIncrementFiniteStock(landingAf, aircraftId))
                {
                    return true;
                }
            }
        }

        return TryIncrementFiniteStock(originAf, aircraftId);
    }

    /// <summary>
    /// Advances mission-clock replenishment for all finite pools. Performs zero allocations.
    /// </summary>
    public void Tick(double dt)
    {
        if (dt <= 0.0 || !double.IsFinite(dt))
        {
            return;
        }

        _elapsedSeconds += dt;
        for (int i = 0; i < _stocks.Length; i++)
        {
            ref PlaneStockSlot slot = ref _stocks[i];
            if (slot.MaxStock <= 0 || slot.AvailableStock >= slot.MaxStock || slot.ReplenishSeconds <= 0.0)
            {
                continue;
            }

            double rate = _airfields[slot.AirfieldIndex].ReplenishRateMultiplier;
            if (rate <= 0.0)
            {
                continue;
            }

            slot.ReplenishAccumulator += dt * rate;
            while (slot.ReplenishAccumulator >= slot.ReplenishSeconds && slot.AvailableStock < slot.MaxStock)
            {
                slot.ReplenishAccumulator -= slot.ReplenishSeconds;
                slot.AvailableStock++;
            }

            if (slot.AvailableStock >= slot.MaxStock)
            {
                slot.ReplenishAccumulator = 0.0;
            }
        }
    }

    private bool TryIncrementFiniteStock(int airfieldIndex, string aircraftId)
    {
        OperationAirfieldDef afDef = _operation.Airfields[airfieldIndex];
        int localPlane = FindLocalPlaneIndex(afDef, aircraftId);
        if (localPlane < 0)
        {
            return false;
        }

        int slotIndex = _airfields[airfieldIndex].StockStartIndex + localPlane;
        ref PlaneStockSlot slot = ref _stocks[slotIndex];
        if (slot.MaxStock <= 0 || slot.AvailableStock >= slot.MaxStock)
        {
            return false;
        }

        slot.AvailableStock++;
        if (slot.AvailableStock >= slot.MaxStock)
        {
            slot.ReplenishAccumulator = 0.0;
        }

        return true;
    }

    private int FindStockSlotIndex(string airfieldId, string aircraftId)
    {
        int afIdx = _operation.FindAirfieldIndex(airfieldId);
        if (afIdx < 0)
        {
            return -1;
        }

        int localPlane = FindLocalPlaneIndex(_operation.Airfields[afIdx], aircraftId);
        return localPlane >= 0 ? _airfields[afIdx].StockStartIndex + localPlane : -1;
    }

    private static int FindLocalPlaneIndex(OperationAirfieldDef airfield, string? aircraftId)
    {
        if (string.IsNullOrWhiteSpace(aircraftId))
        {
            return -1;
        }

        string trimmed = aircraftId.Trim();
        for (int i = 0; i < airfield.Planeset.Length; i++)
        {
            if (string.Equals(airfield.Planeset[i].AircraftId, trimmed, StringComparison.OrdinalIgnoreCase))
            {
                return i;
            }
        }

        return -1;
    }

    private static bool IsSpawnKindPermitted(OperationAirfieldDef af, SpawnKind kind) => kind switch
    {
        SpawnKind.ApronPad => (af.SpawnModes & SpawnModeFlags.Apron) != 0,
        SpawnKind.RunwayThreshold => (af.SpawnModes & SpawnModeFlags.Runway) != 0,
        SpawnKind.AirSpawnGate => (af.SpawnModes & SpawnModeFlags.AirGate) != 0 && af.AirSpawnGate is not null,
        _ => false,
    };

    private static string NormalizeIdentityKey(long peerId, string? identityKey) =>
        string.IsNullOrWhiteSpace(identityKey) ? $"peer:{peerId}" : identityKey.Trim();
}
