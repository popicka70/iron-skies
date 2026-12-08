using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>Relevance tier assigned to a remote peer relative to a recipient.</summary>
public enum NetRelevanceTier : byte
{
    Tier0 = 0,
    Tier1 = 1,
    Tier2 = 2,
    Outside = 3,
}

/// <summary>Per-peer input passed to <see cref="NetRelevanceScheduler"/> each server tick.</summary>
public readonly struct NetPeerRelevanceInput
{
    public byte PlayerId { get; init; }
    public Vec3 Position { get; init; }
    public bool PriorityEvent { get; init; }
}

/// <summary>Distance, hysteresis, cadence, cap, and promotion tuning for <see cref="NetRelevanceScheduler"/>.</summary>
public readonly struct NetRelevanceConfig
{
    public double Tier0EnterMeters { get; init; }
    public double Tier0ExitMeters { get; init; }
    public double Tier1EnterMeters { get; init; }
    public double Tier1ExitMeters { get; init; }
    public double Tier2EnterMeters { get; init; }
    public double Tier2ExitMeters { get; init; }

    public int Tier0Cadence { get; init; }
    public int Tier1Cadence { get; init; }
    public int Tier2Cadence { get; init; }

    public int Tier0MaxPeers { get; init; }
    public int Tier1MaxPeers { get; init; }
    public int Tier2MaxPeers { get; init; }

    public int NewEntryPromoTicks { get; init; }
    public int PriorityPromoTicks { get; init; }

    public static NetRelevanceConfig Default => new()
    {
        Tier0EnterMeters = 3_000.0,
        Tier0ExitMeters = 3_500.0,
        Tier1EnterMeters = 8_000.0,
        Tier1ExitMeters = 8_500.0,
        Tier2EnterMeters = 15_000.0,
        Tier2ExitMeters = 15_500.0,
        Tier0Cadence = 1,
        Tier1Cadence = 3,
        Tier2Cadence = 10,
        Tier0MaxPeers = 12,
        Tier1MaxPeers = 20,
        Tier2MaxPeers = 63,
        NewEntryPromoTicks = 15,
        PriorityPromoTicks = 30,
    };

    public void Validate()
    {
        if (Tier0EnterMeters <= 0.0 || !double.IsFinite(Tier0EnterMeters)
            || Tier0ExitMeters < Tier0EnterMeters || !double.IsFinite(Tier0ExitMeters)
            || Tier1EnterMeters < Tier0ExitMeters || !double.IsFinite(Tier1EnterMeters)
            || Tier1ExitMeters < Tier1EnterMeters || !double.IsFinite(Tier1ExitMeters)
            || Tier2EnterMeters < Tier1ExitMeters || !double.IsFinite(Tier2EnterMeters)
            || Tier2ExitMeters < Tier2EnterMeters || !double.IsFinite(Tier2ExitMeters))
        {
            throw new ArgumentOutOfRangeException(nameof(Tier0EnterMeters),
                "Relevance distance bands must be finite, positive, and monotonically non-decreasing.");
        }

        if (Tier0Cadence < 1 || Tier1Cadence < 1 || Tier2Cadence < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(Tier0Cadence),
                "Tier cadences must be at least 1 tick.");
        }

        if (Tier0MaxPeers < 0 || Tier1MaxPeers < 0 || Tier2MaxPeers < 0)
        {
            throw new ArgumentOutOfRangeException(nameof(Tier0MaxPeers),
                "Tier peer caps must be non-negative.");
        }

        if (NewEntryPromoTicks < 0 || PriorityPromoTicks < 0)
        {
            throw new ArgumentOutOfRangeException(nameof(NewEntryPromoTicks),
                "Promotion durations must be non-negative.");
        }
    }
}

/// <summary>
/// Engine-free, deterministic, zero-allocation multi-tier aircraft relevance scheduler.
/// Works identically in flat ENU and WGS84 ECEF (<c>--globe</c>) metres because Euclidean
/// chord distance in double precision matches surface distance to &lt; 4 mm at 15 km.
/// </summary>
public sealed class NetRelevanceScheduler
{
    private const int MaxPlayerSlots = 256;

    private struct CandidateEntry
    {
        public int InputIndex;
        public byte PlayerId;
        public double DistanceSq;
        public NetRelevanceTier EffectiveTier;
        public bool IsPromoted;
        public bool IsNewEntry;
    }

    private readonly NetRelevanceConfig _config;
    private readonly NetRelevanceTier[] _pairTier = new NetRelevanceTier[MaxPlayerSlots * MaxPlayerSlots];
    private readonly ulong[] _pairPromoUntilTick = new ulong[MaxPlayerSlots * MaxPlayerSlots];
    private readonly CandidateEntry[] _scratch = new CandidateEntry[MaxPlayerSlots];

    public NetRelevanceScheduler()
        : this(NetRelevanceConfig.Default)
    {
    }

    public NetRelevanceScheduler(NetRelevanceConfig config)
    {
        config.Validate();
        _config = config;
        Array.Fill(_pairTier, NetRelevanceTier.Outside);
    }

    public NetRelevanceConfig Config => _config;
    public int LastTier0Count { get; private set; }
    public int LastTier1Count { get; private set; }
    public int LastTier2Count { get; private set; }
    public int LastOutsideCount { get; private set; }

    /// <summary>Clears all hysteresis and promotion state involving <paramref name="playerId"/>.</summary>
    public void ResetPeer(byte playerId)
    {
        int rowOffset = playerId * MaxPlayerSlots;
        for (int i = 0; i < MaxPlayerSlots; i++)
        {
            _pairTier[rowOffset + i] = NetRelevanceTier.Outside;
            _pairPromoUntilTick[rowOffset + i] = 0UL;
            int colIdx = i * MaxPlayerSlots + playerId;
            _pairTier[colIdx] = NetRelevanceTier.Outside;
            _pairPromoUntilTick[colIdx] = 0UL;
        }
    }

    /// <summary>Returns the current hysteresis-tracked base tier for a directed pair.</summary>
    public NetRelevanceTier GetPairTier(byte recipientId, byte candidateId) =>
        _pairTier[recipientId * MaxPlayerSlots + candidateId];

    /// <summary>Returns whether <paramref name="candidateId"/> currently holds active priority promotion for <paramref name="recipientId"/>.</summary>
    public bool IsPairPromoted(uint tick, byte recipientId, byte candidateId) =>
        ((ulong)tick + 1UL) < _pairPromoUntilTick[recipientId * MaxPlayerSlots + candidateId];

    /// <summary>
    /// Selects the candidate indices to include in <paramref name="candidates"/>[<paramref name="recipientIndex"/>]'s
    /// snapshot for <paramref name="tick"/>. The recipient itself is always written at index 0.
    /// Zero heap allocations.
    /// </summary>
    public int SelectForRecipient(
        uint tick,
        int recipientIndex,
        ReadOnlySpan<NetPeerRelevanceInput> candidates,
        Span<int> selectedIndices)
    {
        if (candidates.Length == 0 || selectedIndices.Length == 0)
        {
            LastTier0Count = 0;
            LastTier1Count = 0;
            LastTier2Count = 0;
            LastOutsideCount = 0;
            return 0;
        }

        if ((uint)recipientIndex >= (uint)candidates.Length)
        {
            throw new ArgumentOutOfRangeException(nameof(recipientIndex));
        }

        NetPeerRelevanceInput recipient = candidates[recipientIndex];
        selectedIndices[0] = recipientIndex;
        int selectedCount = 1;

        int rowOffset = recipient.PlayerId * MaxPlayerSlots;
        ulong tickPlusOne = (ulong)tick + 1UL;
        int inRangeCount = 0;
        int outsideCount = 0;

        for (int i = 0; i < candidates.Length; i++)
        {
            if (i == recipientIndex)
            {
                continue;
            }

            NetPeerRelevanceInput c = candidates[i];
            int pairIdx = rowOffset + c.PlayerId;
            NetRelevanceTier prevTier = _pairTier[pairIdx];

            double dx = c.Position.X - recipient.Position.X;
            double dy = c.Position.Y - recipient.Position.Y;
            double dz = c.Position.Z - recipient.Position.Z;
            double distSq = dx * dx + dy * dy + dz * dz;

            NetRelevanceTier baseTier;
            if (!double.IsFinite(distSq))
            {
                baseTier = NetRelevanceTier.Outside;
            }
            else
            {
                double dist = DeterministicMath.Sqrt(distSq);
                baseTier = ComputeTierWithHysteresis(prevTier, dist);
            }

            _pairTier[pairIdx] = baseTier;
            if (baseTier == NetRelevanceTier.Outside)
            {
                _pairPromoUntilTick[pairIdx] = 0UL;
                outsideCount++;
                continue;
            }

            bool isNewEntry = prevTier == NetRelevanceTier.Outside;
            ulong promoUntil = _pairPromoUntilTick[pairIdx];
            if (c.PriorityEvent && _config.PriorityPromoTicks > 0)
            {
                ulong newPromo = tickPlusOne + (ulong)_config.PriorityPromoTicks;
                if (newPromo > promoUntil)
                {
                    promoUntil = newPromo;
                    _pairPromoUntilTick[pairIdx] = promoUntil;
                }
            }
            else if (isNewEntry && _config.NewEntryPromoTicks > 0)
            {
                ulong newPromo = tickPlusOne + (ulong)_config.NewEntryPromoTicks;
                if (newPromo > promoUntil)
                {
                    promoUntil = newPromo;
                    _pairPromoUntilTick[pairIdx] = promoUntil;
                }
            }

            bool isPromoted = tickPlusOne < promoUntil;
            NetRelevanceTier effectiveTier = isPromoted ? NetRelevanceTier.Tier0 : baseTier;

            if (inRangeCount < _scratch.Length)
            {
                _scratch[inRangeCount++] = new CandidateEntry
                {
                    InputIndex = i,
                    PlayerId = c.PlayerId,
                    DistanceSq = distSq,
                    EffectiveTier = effectiveTier,
                    IsPromoted = isPromoted,
                    IsNewEntry = isNewEntry,
                };
            }
        }

        // Deterministic in-place insertion sort: tier -> promoted -> nearest -> PlayerId.
        for (int i = 1; i < inRangeCount; i++)
        {
            CandidateEntry key = _scratch[i];
            int j = i - 1;
            while (j >= 0 && CompareCandidates(_scratch[j], key) > 0)
            {
                _scratch[j + 1] = _scratch[j];
                j--;
            }

            _scratch[j + 1] = key;
        }

        int t0 = 0;
        int t1 = 0;
        int t2 = 0;
        for (int i = 0; i < inRangeCount; i++)
        {
            CandidateEntry entry = _scratch[i];
            NetRelevanceTier assigned = entry.EffectiveTier;

            if (assigned == NetRelevanceTier.Tier0)
            {
                if (t0 < _config.Tier0MaxPeers)
                {
                    t0++;
                }
                else
                {
                    assigned = NetRelevanceTier.Tier1;
                }
            }

            if (assigned == NetRelevanceTier.Tier1)
            {
                if (t1 < _config.Tier1MaxPeers)
                {
                    t1++;
                }
                else
                {
                    assigned = NetRelevanceTier.Tier2;
                }
            }

            if (assigned == NetRelevanceTier.Tier2)
            {
                if (t2 < _config.Tier2MaxPeers)
                {
                    t2++;
                }
                else
                {
                    outsideCount++;
                    continue;
                }
            }

            uint phase = (uint)recipient.PlayerId + (uint)entry.PlayerId;
            bool send = assigned switch
            {
                NetRelevanceTier.Tier0 => _config.Tier0Cadence <= 1 || ((tick + phase) % (uint)_config.Tier0Cadence) == 0,
                NetRelevanceTier.Tier1 => ((tick + phase) % (uint)_config.Tier1Cadence) == 0,
                NetRelevanceTier.Tier2 => ((tick + phase) % (uint)_config.Tier2Cadence) == 0,
                _ => false,
            };

            if (!send && entry.IsNewEntry)
            {
                send = true;
            }

            if (send && selectedCount < selectedIndices.Length)
            {
                selectedIndices[selectedCount++] = entry.InputIndex;
            }
        }

        LastTier0Count = t0;
        LastTier1Count = t1;
        LastTier2Count = t2;
        LastOutsideCount = outsideCount;
        return selectedCount;
    }

    private NetRelevanceTier ComputeTierWithHysteresis(NetRelevanceTier prevTier, double dist)
    {
        if (prevTier == NetRelevanceTier.Outside)
        {
            if (dist <= _config.Tier0EnterMeters) return NetRelevanceTier.Tier0;
            if (dist <= _config.Tier1EnterMeters) return NetRelevanceTier.Tier1;
            if (dist <= _config.Tier2EnterMeters) return NetRelevanceTier.Tier2;
            return NetRelevanceTier.Outside;
        }

        if (dist > _config.Tier2ExitMeters)
        {
            return NetRelevanceTier.Outside;
        }

        if (dist <= _config.Tier0EnterMeters
            || (prevTier == NetRelevanceTier.Tier0 && dist <= _config.Tier0ExitMeters))
        {
            return NetRelevanceTier.Tier0;
        }

        if (dist <= _config.Tier1EnterMeters
            || (prevTier == NetRelevanceTier.Tier1 && dist <= _config.Tier1ExitMeters))
        {
            return NetRelevanceTier.Tier1;
        }

        return NetRelevanceTier.Tier2;
    }

    private static int CompareCandidates(in CandidateEntry a, in CandidateEntry b)
    {
        if (a.EffectiveTier != b.EffectiveTier)
        {
            return a.EffectiveTier < b.EffectiveTier ? -1 : 1;
        }

        if (a.IsPromoted != b.IsPromoted)
        {
            return a.IsPromoted ? -1 : 1;
        }

        if (a.DistanceSq != b.DistanceSq)
        {
            return a.DistanceSq < b.DistanceSq ? -1 : 1;
        }

        return a.PlayerId.CompareTo(b.PlayerId);
    }
}
