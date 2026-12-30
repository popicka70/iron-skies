using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Authoritative sparse state of destructible 250 m railway track segments with automatic
/// zero-duplication coupling to ADR-0023 collapsed bridges via <see cref="ISegmentedDamageReader"/>
/// (Spec 0062, ADR-0032). Allocates zero bytes on every query and mutation after construction.
/// </summary>
public sealed class RailNetworkState
{
    public const double SegmentLengthMeters = 250.0;
    public const double CraterCutFactor = 1.2;
    public const int DefaultMaxCuts = 1024;

    private readonly RailCutEntry[] _cuts;
    private int _cutCount;
    private uint _revision;

    public RailNetworkState(int maxCuts = DefaultMaxCuts)
    {
        if (maxCuts < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(maxCuts));
        }

        _cuts = new RailCutEntry[maxCuts];
    }

    public int CutCount => _cutCount;
    public int MaxCuts => _cuts.Length;
    public uint Revision => _revision;

    public static ushort SegmentIndexForDistance(double distanceM)
    {
        if (distanceM <= 0.0)
        {
            return 0;
        }

        double idx = DeterministicMath.Floor(distanceM / SegmentLengthMeters);
        return idx >= ushort.MaxValue ? ushort.MaxValue : (ushort)idx;
    }

    public void Reset()
    {
        _cutCount = 0;
        _revision = 0;
    }

    /// <summary>Records a track cut idempotently on <c>(edgeId, segmentIndex)</c>.</summary>
    public bool TryRecordCut(
        ulong edgeId,
        double distanceM,
        double radiusM,
        uint cutTick,
        out RailCutEntry entry)
    {
        ushort segIdx = SegmentIndexForDistance(distanceM);
        for (int i = 0; i < _cutCount; i++)
        {
            if (_cuts[i].EdgeId == edgeId && _cuts[i].SegmentIndex == segIdx)
            {
                if (radiusM > _cuts[i].RadiusM)
                {
                    _revision++;
                    _cuts[i] = new RailCutEntry(edgeId, segIdx, distanceM, radiusM, cutTick, _revision);
                }

                entry = _cuts[i];
                return false;
            }
        }

        if (_cutCount >= _cuts.Length)
        {
            entry = default;
            return false;
        }

        _revision++;
        entry = new RailCutEntry(edgeId, segIdx, distanceM, radiusM, cutTick, _revision);
        _cuts[_cutCount] = entry;
        _cutCount++;
        return true;
    }

    /// <summary>Applies an authoritative replicated cut entry without advancing server revision unnecessarily.</summary>
    public bool ApplyReplicatedCut(ulong edgeId, ushort segmentIndex, double distanceM, double radiusM, uint cutTick, uint revision)
    {
        for (int i = 0; i < _cutCount; i++)
        {
            if (_cuts[i].EdgeId == edgeId && _cuts[i].SegmentIndex == segmentIndex)
            {
                if (revision > _cuts[i].Revision)
                {
                    _cuts[i] = new RailCutEntry(edgeId, segmentIndex, distanceM, radiusM, cutTick, revision);
                    if (revision > _revision) _revision = revision;
                    return true;
                }

                return false;
            }
        }

        if (_cutCount >= _cuts.Length)
        {
            return false;
        }

        _cuts[_cutCount++] = new RailCutEntry(edgeId, segmentIndex, distanceM, radiusM, cutTick, revision);
        if (revision > _revision) _revision = revision;
        return true;
    }

    /// <summary>Tests a bomb/rocket detonation against every edge within <c>1.2 * craterRadiusM</c>.</summary>
    public int ApplyBlast(
        RailNetworkGraph graph,
        double eastM,
        double northM,
        double craterRadiusM,
        uint cutTick)
    {
        if (craterRadiusM <= 0.0 || !double.IsFinite(eastM) || !double.IsFinite(northM))
        {
            return 0;
        }

        double threshold = CraterCutFactor * craterRadiusM;
        int added = 0;

        if (graph.HasSpatialEdgeGrid)
        {
            RailNetworkGraph.BoundsToCellRange(
                eastM - threshold,
                northM - threshold,
                eastM + threshold,
                northM + threshold,
                out int minCx,
                out int maxCx,
                out int minCy,
                out int maxCy);
            long cellSpan = (long)(maxCx - minCx + 1) * (long)(maxCy - minCy + 1);
            if (cellSpan == 1L)
            {
                // Single cell: bucket indices are strictly ascending and unique.
                ReadOnlySpan<int> bucket = graph.GetEdgeGridCell(minCx, minCy);
                for (int k = 0; k < bucket.Length; k++)
                {
                    int edgeIdx = bucket[k];
                    double dist = graph.DistanceToEdgeMeters(edgeIdx, eastM, northM, out double alongM);
                    if (dist <= threshold)
                    {
                        ref readonly RailEdge edge = ref graph.GetEdge(edgeIdx);
                        if (TryRecordCut(edge.EdgeId, alongM, craterRadiusM, cutTick, out _))
                        {
                            added++;
                        }
                    }
                }

                return added;
            }

            if (cellSpan <= 121L)
            {
                // Multi-cell blast: gather into stack scratch, sort ascending, and deduplicate
                // so cut order matches the brute-force linear scan identically with 0 B heap alloc.
                Span<int> candidates = stackalloc int[1024];
                int candCount = 0;
                bool overflow = false;
                for (int cy = minCy; cy <= maxCy && !overflow; cy++)
                {
                    for (int cx = minCx; cx <= maxCx; cx++)
                    {
                        ReadOnlySpan<int> bucket = graph.GetEdgeGridCell(cx, cy);
                        if (candCount + bucket.Length > candidates.Length)
                        {
                            overflow = true;
                            break;
                        }

                        bucket.CopyTo(candidates.Slice(candCount, bucket.Length));
                        candCount += bucket.Length;
                    }
                }

                if (!overflow)
                {
                    Span<int> slice = candidates.Slice(0, candCount);
                    slice.Sort();
                    int prevIdx = -1;
                    for (int k = 0; k < candCount; k++)
                    {
                        int edgeIdx = slice[k];
                        if (edgeIdx == prevIdx)
                        {
                            continue;
                        }

                        prevIdx = edgeIdx;
                        double dist = graph.DistanceToEdgeMeters(edgeIdx, eastM, northM, out double alongM);
                        if (dist <= threshold)
                        {
                            ref readonly RailEdge edge = ref graph.GetEdge(edgeIdx);
                            if (TryRecordCut(edge.EdgeId, alongM, craterRadiusM, cutTick, out _))
                            {
                                added++;
                            }
                        }
                    }

                    return added;
                }
            }
        }

        for (int i = 0; i < graph.EdgeCount; i++)
        {
            ref readonly RailEdge edge = ref graph.GetEdge(i);
            double dist = graph.DistanceToEdgeMeters(i, eastM, northM, out double alongM);
            if (dist <= threshold)
            {
                if (TryRecordCut(edge.EdgeId, alongM, craterRadiusM, cutTick, out _))
                {
                    added++;
                }
            }
        }

        return added;
    }

    public bool IsSegmentCut(ulong edgeId, ushort segmentIndex)
    {
        for (int i = 0; i < _cutCount; i++)
        {
            if (_cuts[i].EdgeId == edgeId && _cuts[i].SegmentIndex == segmentIndex)
            {
                return true;
            }
        }

        return false;
    }

    public bool HasAnyCutOnEdge(ulong edgeId)
    {
        for (int i = 0; i < _cutCount; i++)
        {
            if (_cuts[i].EdgeId == edgeId)
            {
                return true;
            }
        }

        return false;
    }

    /// <summary>Returns <see langword="false"/> if the edge has any cut or a collapsed ADR-0023 bridge span.</summary>
    public bool IsEdgePassable(
        RailNetworkGraph graph,
        int edgeIndex,
        ISegmentedDamageReader? segmentedDamage)
    {
        ref readonly RailEdge edge = ref graph.GetEdge(edgeIndex);
        if (HasAnyCutOnEdge(edge.EdgeId))
        {
            return false;
        }

        if (edge.BridgeStructureId != 0
            && segmentedDamage is not null
            && segmentedDamage.TryGetSegmentedState(edge.BridgeStructureId, out SegmentedStructureSnapshot snap)
            && snap.HasAnyCollapsedSection)
        {
            return false;
        }

        return true;
    }

    /// <summary>
    /// Scans forward along an edge from <paramref name="fromDistanceM"/> (in the given travel direction)
    /// and returns distance to the nearest track cut or collapsed bridge on that edge.
    /// </summary>
    public bool TryGetNearestBlockageOnEdge(
        RailNetworkGraph graph,
        int edgeIndex,
        double fromDistanceM,
        bool forward,
        ISegmentedDamageReader? segmentedDamage,
        out double blockageDistanceAheadM,
        out bool isBridgeCollapse)
    {
        ref readonly RailEdge edge = ref graph.GetEdge(edgeIndex);
        double best = double.PositiveInfinity;
        bool bridge = false;

        if (edge.BridgeStructureId != 0
            && segmentedDamage is not null
            && segmentedDamage.TryGetSegmentedState(edge.BridgeStructureId, out SegmentedStructureSnapshot snap)
            && snap.HasAnyCollapsedSection)
        {
            best = 0.0;
            bridge = true;
        }
        else
        {
            for (int i = 0; i < _cutCount; i++)
            {
                if (_cuts[i].EdgeId != edge.EdgeId)
                {
                    continue;
                }

                double delta = forward
                    ? _cuts[i].DistanceM - fromDistanceM
                    : fromDistanceM - _cuts[i].DistanceM;
                if (delta >= 0.0 && delta < best)
                {
                    best = delta;
                    bridge = false;
                }
            }
        }

        if (double.IsPositiveInfinity(best))
        {
            blockageDistanceAheadM = double.PositiveInfinity;
            isBridgeCollapse = false;
            return false;
        }

        blockageDistanceAheadM = best;
        isBridgeCollapse = bridge;
        return true;
    }

    public void CopyActiveCuts(Span<RailCutEntry> destination, out int count)
    {
        int n = _cutCount < destination.Length ? _cutCount : destination.Length;
        for (int i = 0; i < n; i++)
        {
            destination[i] = _cuts[i];
        }

        count = n;
    }
}
