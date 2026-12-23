using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

/// <summary>
/// Preallocated, zero-allocation deterministic A* route planner over <see cref="RoadNetworkGraph"/>
/// respecting road-class travel weights, <see cref="RoadEdgeFlags.OneWay"/>, disused filters,
/// blocked edges, and live ADR-0023 collapsed bridges (Spec 0072).
/// </summary>
public sealed class RoadRoutePlanner
{
    private const double SpatialCellSizeM = 4_000.0;
    private const double InvSpatialCellSize = 1.0 / SpatialCellSizeM;
    private const long EmptyCellKey = long.MinValue;

    private readonly RoadNetworkGraph _graph;
    private readonly int[] _adjOffsets;
    private readonly int[] _adjEdge;
    private readonly int[] _adjNeighbor;
    private readonly bool[] _adjForward;

    private readonly long[] _gridCellKeys;
    private readonly int[] _gridBucketStart;
    private readonly int[] _gridBucketCount;
    private readonly int[] _gridNodeIndices;
    private readonly int _gridMask;

    private readonly double[] _gScore;
    private readonly double[] _distMeters;
    private readonly int[] _cameFromNode;
    private readonly int[] _cameFromEdge;
    private readonly bool[] _cameFromForward;
    private readonly int[] _seenGen;
    private readonly int[] _closedGen;
    private readonly int[] _heapNode;
    private readonly double[] _heapF;
    private readonly int[] _heapPos;
    private int _generation;
    private int _heapCount;

    public RoadRoutePlanner(RoadNetworkGraph graph)
    {
        ArgumentNullException.ThrowIfNull(graph);
        _graph = graph;

        int n = graph.NodeCount;
        int eCount = graph.EdgeCount;

        // Build bidirectional CSR adjacency (skip reverse entry for OneWay edges).
        var counts = new int[n];
        int totalRefs = 0;
        for (int i = 0; i < eCount; i++)
        {
            ref readonly RoadEdge e = ref graph.GetEdge(i);
            counts[e.StartNode]++;
            totalRefs++;
            if ((e.Flags & RoadEdgeFlags.OneWay) == 0 && e.EndNode != e.StartNode)
            {
                counts[e.EndNode]++;
                totalRefs++;
            }
        }

        _adjOffsets = new int[n + 1];
        for (int i = 0; i < n; i++)
        {
            _adjOffsets[i + 1] = _adjOffsets[i] + counts[i];
        }

        _adjEdge = new int[totalRefs];
        _adjNeighbor = new int[totalRefs];
        _adjForward = new bool[totalRefs];
        var cursor = new int[n];
        Array.Copy(_adjOffsets, cursor, n);

        for (int i = 0; i < eCount; i++)
        {
            ref readonly RoadEdge e = ref graph.GetEdge(i);
            int s = (int)e.StartNode;
            int t = (int)e.EndNode;
            int slot = cursor[s]++;
            _adjEdge[slot] = i;
            _adjNeighbor[slot] = t;
            _adjForward[slot] = true;

            if ((e.Flags & RoadEdgeFlags.OneWay) == 0 && t != s)
            {
                int revSlot = cursor[t]++;
                _adjEdge[revSlot] = i;
                _adjNeighbor[revSlot] = s;
                _adjForward[revSlot] = false;
            }
        }

        _gScore = new double[n];
        _distMeters = new double[n];
        _cameFromNode = new int[n];
        _cameFromEdge = new int[n];
        _cameFromForward = new bool[n];
        _seenGen = new int[n];
        _closedGen = new int[n];
        _heapNode = new int[n];
        _heapF = new double[n];
        _heapPos = new int[n];

        BuildSpatialNodeGrid(
            graph,
            out _gridCellKeys,
            out _gridBucketStart,
            out _gridBucketCount,
            out _gridNodeIndices,
            out _gridMask);
    }

    public RoadNetworkGraph Graph => _graph;

    public static double SpeedLimitForClass(RoadClass roadClass) => roadClass switch
    {
        RoadClass.Primary => 15.5,
        RoadClass.Secondary => 12.5,
        _ => 9.5,
    };

    private static double CostWeightForClass(RoadClass roadClass) => roadClass switch
    {
        RoadClass.Primary => 1.0,
        RoadClass.Secondary => 1.15,
        _ => 1.35,
    };

    /// <summary>Zero-allocation nearest road node search within <paramref name="maxDistanceM"/>.</summary>
    public int FindNearestNode(double eastM, double northM, double maxDistanceM, bool requireConnected = true)
    {
        int n = _graph.NodeCount;
        if (n == 0 || maxDistanceM < 0.0 || !double.IsFinite(eastM) || !double.IsFinite(northM))
        {
            return -1;
        }

        double bestD2 = maxDistanceM * maxDistanceM;
        int bestIdx = -1;

        int minCx = (int)DeterministicMath.Floor((eastM - maxDistanceM) * InvSpatialCellSize);
        int maxCx = (int)DeterministicMath.Floor((eastM + maxDistanceM) * InvSpatialCellSize);
        int minCy = (int)DeterministicMath.Floor((northM - maxDistanceM) * InvSpatialCellSize);
        int maxCy = (int)DeterministicMath.Floor((northM + maxDistanceM) * InvSpatialCellSize);
        long cellSpan = (long)(maxCx - minCx + 1) * (long)(maxCy - minCy + 1);

        if (_gridCellKeys.Length > 0 && cellSpan <= 121L)
        {
            for (int cy = minCy; cy <= maxCy; cy++)
            {
                for (int cx = minCx; cx <= maxCx; cx++)
                {
                    int slot = FindGridSlot(PackCellKey(cx, cy));
                    if (slot < 0)
                    {
                        continue;
                    }

                    int start = _gridBucketStart[slot];
                    int end = start + _gridBucketCount[slot];
                    for (int k = start; k < end; k++)
                    {
                        int i = _gridNodeIndices[k];
                        if (requireConnected && _adjOffsets[i + 1] == _adjOffsets[i])
                        {
                            continue;
                        }

                        ref readonly RoadNode node = ref _graph.GetNode(i);
                        double de = node.EastMeters - eastM;
                        double dn = node.NorthMeters - northM;
                        double d2 = de * de + dn * dn;
                        if (d2 < bestD2 || (d2 == bestD2 && (bestIdx < 0 || i < bestIdx)))
                        {
                            bestD2 = d2;
                            bestIdx = i;
                        }
                    }
                }
            }

            return bestIdx;
        }

        for (int i = 0; i < n; i++)
        {
            if (requireConnected && _adjOffsets[i + 1] == _adjOffsets[i])
            {
                continue;
            }

            ref readonly RoadNode node = ref _graph.GetNode(i);
            double de = node.EastMeters - eastM;
            double dn = node.NorthMeters - northM;
            double d2 = de * de + dn * dn;
            if (d2 < bestD2 || (d2 == bestD2 && (bestIdx < 0 || i < bestIdx)))
            {
                bestD2 = d2;
                bestIdx = i;
            }
        }

        return bestIdx;
    }

    private static long PackCellKey(int cx, int cy) => ((long)cx << 32) | (uint)cy;

    private static int HashCellKey(long key)
    {
        ulong h = (ulong)key;
        h ^= h >> 33;
        h *= 0xFF51AFD7ED558CCDUL;
        h ^= h >> 33;
        return (int)h;
    }

    private int FindGridSlot(long key)
    {
        int slot = HashCellKey(key) & _gridMask;
        while (true)
        {
            long k = _gridCellKeys[slot];
            if (k == key) return slot;
            if (k == EmptyCellKey) return -1;
            slot = (slot + 1) & _gridMask;
        }
    }

    private static void BuildSpatialNodeGrid(
        RoadNetworkGraph graph,
        out long[] keys,
        out int[] bucketStart,
        out int[] bucketCount,
        out int[] nodeIndices,
        out int mask)
    {
        int n = graph.NodeCount;
        if (n == 0)
        {
            keys = Array.Empty<long>();
            bucketStart = Array.Empty<int>();
            bucketCount = Array.Empty<int>();
            nodeIndices = Array.Empty<int>();
            mask = 0;
            return;
        }

        int tableSize = 64;
        int minTable = System.Math.Max(64, n / 2);
        while (tableSize < minTable && tableSize < (1 << 22))
        {
            tableSize <<= 1;
        }

        // First pass: count unique cells; grow if load > 0.6.
        mask = tableSize - 1;
        keys = new long[tableSize];
        bucketCount = new int[tableSize];
        Array.Fill(keys, EmptyCellKey);
        int occupied = 0;
        var nodeSlots = new int[n];

        for (int i = 0; i < n; i++)
        {
            ref readonly RoadNode node = ref graph.GetNode(i);
            int cx = (int)DeterministicMath.Floor(node.EastMeters * InvSpatialCellSize);
            int cy = (int)DeterministicMath.Floor(node.NorthMeters * InvSpatialCellSize);
            long key = PackCellKey(cx, cy);
            int slot = HashCellKey(key) & mask;
            while (keys[slot] != EmptyCellKey && keys[slot] != key)
            {
                slot = (slot + 1) & mask;
            }

            if (keys[slot] == EmptyCellKey)
            {
                keys[slot] = key;
                occupied++;
                if (occupied * 10 >= tableSize * 7)
                {
                    // Rehash to double size and restart cleanly.
                    tableSize <<= 1;
                    mask = tableSize - 1;
                    keys = new long[tableSize];
                    bucketCount = new int[tableSize];
                    Array.Fill(keys, EmptyCellKey);
                    occupied = 0;
                    i = -1;
                    continue;
                }
            }

            bucketCount[slot]++;
            nodeSlots[i] = slot;
        }

        bucketStart = new int[tableSize];
        int running = 0;
        for (int s = 0; s < tableSize; s++)
        {
            bucketStart[s] = running;
            running += bucketCount[s];
        }

        var cursor = new int[tableSize];
        Array.Copy(bucketStart, cursor, tableSize);
        nodeIndices = new int[n];
        for (int i = 0; i < n; i++)
        {
            nodeIndices[cursor[nodeSlots[i]]++] = i;
        }
    }

    /// <summary>
    /// Finds a deterministic shortest weighted path between <paramref name="startNodeIndex"/> and
    /// <paramref name="goalNodeIndex"/> with zero heap allocations.
    /// </summary>
    public bool TryFindRoute(
        int startNodeIndex,
        int goalNodeIndex,
        ISegmentedDamageReader? segmentedDamage,
        bool allowDisused,
        Span<int> edgeIndicesOut,
        Span<bool> edgeForwardOut,
        out int edgeCount,
        out double totalLengthM,
        int maxExpansions = 65_536)
    {
        edgeCount = 0;
        totalLengthM = 0.0;
        int n = _graph.NodeCount;
        if ((uint)startNodeIndex >= (uint)n || (uint)goalNodeIndex >= (uint)n)
        {
            return false;
        }

        if (startNodeIndex == goalNodeIndex)
        {
            return true;
        }

        ref readonly RoadNode startNode = ref _graph.GetNode(startNodeIndex);
        ref readonly RoadNode goalNode = ref _graph.GetNode(goalNodeIndex);

        _generation++;
        if (_generation == int.MaxValue)
        {
            Array.Clear(_seenGen);
            Array.Clear(_closedGen);
            _generation = 1;
        }

        _heapCount = 0;
        _seenGen[startNodeIndex] = _generation;
        _gScore[startNodeIndex] = 0.0;
        _distMeters[startNodeIndex] = 0.0;
        _cameFromNode[startNodeIndex] = -1;
        _cameFromEdge[startNodeIndex] = -1;
        _cameFromForward[startNodeIndex] = true;
        HeapPush(startNodeIndex, Heuristic(in startNode, in goalNode));

        int expanded = 0;
        while (_heapCount > 0 && expanded < maxExpansions)
        {
            int current = HeapPop();
            if (current == goalNodeIndex)
            {
                return Reconstruct(goalNodeIndex, edgeIndicesOut, edgeForwardOut, out edgeCount, out totalLengthM);
            }

            _closedGen[current] = _generation;
            expanded++;
            double curG = _gScore[current];
            double curDist = _distMeters[current];

            int adjStart = _adjOffsets[current];
            int adjEnd = _adjOffsets[current + 1];
            for (int a = adjStart; a < adjEnd; a++)
            {
                int neighbor = _adjNeighbor[a];
                if (_closedGen[neighbor] == _generation)
                {
                    continue;
                }

                int edgeIdx = _adjEdge[a];
                if (!_graph.IsEdgePassable(edgeIdx))
                {
                    continue;
                }

                ref readonly RoadEdge edge = ref _graph.GetEdge(edgeIdx);
                if (!allowDisused && (edge.Flags & RoadEdgeFlags.Disused) != 0)
                {
                    continue;
                }

                if (segmentedDamage is not null
                    && edge.BridgeStructureId != 0UL
                    && segmentedDamage.TryGetSegmentedState(edge.BridgeStructureId, out SegmentedStructureSnapshot snap)
                    && snap.HasAnyCollapsedSection)
                {
                    continue;
                }

                double lenM = edge.LengthMeters;
                double tentativeG = curG + lenM * CostWeightForClass(edge.RoadClass);
                if (_seenGen[neighbor] != _generation || tentativeG < _gScore[neighbor])
                {
                    bool alreadySeen = _seenGen[neighbor] == _generation;
                    _seenGen[neighbor] = _generation;
                    _cameFromNode[neighbor] = current;
                    _cameFromEdge[neighbor] = edgeIdx;
                    _cameFromForward[neighbor] = _adjForward[a];
                    _gScore[neighbor] = tentativeG;
                    _distMeters[neighbor] = curDist + lenM;
                    ref readonly RoadNode nextNode = ref _graph.GetNode(neighbor);
                    double f = tentativeG + Heuristic(in nextNode, in goalNode);
                    if (alreadySeen)
                    {
                        HeapDecreaseKey(neighbor, f);
                    }
                    else
                    {
                        HeapPush(neighbor, f);
                    }
                }
            }
        }

        return false;
    }

    /// <summary>
    /// Walks a deterministic, zero-allocation connected multi-edge road corridor from
    /// <paramref name="startNodeIndex"/> preferring primary/secondary highways and smooth forward
    /// continuation (Spec 0072). Runs in microseconds with zero heap allocations.
    /// </summary>
    public bool TryWalkCorridor(
        int startNodeIndex,
        double preferredDirE,
        double preferredDirN,
        double minLengthM,
        double targetLengthM,
        ISegmentedDamageReader? segmentedDamage,
        bool allowDisused,
        Span<int> edgeIndicesOut,
        Span<bool> edgeForwardOut,
        out int edgeCount,
        out double totalLengthM)
    {
        edgeCount = 0;
        totalLengthM = 0.0;
        int n = _graph.NodeCount;
        int maxEdges = edgeIndicesOut.Length < edgeForwardOut.Length ? edgeIndicesOut.Length : edgeForwardOut.Length;
        if ((uint)startNodeIndex >= (uint)n || maxEdges < 1 || targetLengthM <= 0.0)
        {
            return false;
        }

        _generation++;
        if (_generation == int.MaxValue)
        {
            Array.Clear(_seenGen);
            Array.Clear(_closedGen);
            _generation = 1;
        }

        double dirLen = DeterministicMath.Sqrt(preferredDirE * preferredDirE + preferredDirN * preferredDirN);
        double dirE = dirLen > 1e-6 ? preferredDirE / dirLen : 1.0;
        double dirN = dirLen > 1e-6 ? preferredDirN / dirLen : 0.0;

        int cur = startNodeIndex;
        _seenGen[cur] = _generation;

        while (edgeCount < maxEdges && totalLengthM < targetLengthM)
        {
            ref readonly RoadNode curNode = ref _graph.GetNode(cur);
            int adjStart = _adjOffsets[cur];
            int adjEnd = _adjOffsets[cur + 1];

            int bestAdj = -1;
            double bestScore = double.NegativeInfinity;
            double bestDirE = dirE;
            double bestDirN = dirN;

            for (int a = adjStart; a < adjEnd; a++)
            {
                int neighbor = _adjNeighbor[a];
                if (_seenGen[neighbor] == _generation)
                {
                    continue;
                }

                int edgeIdx = _adjEdge[a];
                if (!_graph.IsEdgePassable(edgeIdx))
                {
                    continue;
                }

                ref readonly RoadEdge edge = ref _graph.GetEdge(edgeIdx);
                if (!allowDisused && (edge.Flags & RoadEdgeFlags.Disused) != 0)
                {
                    continue;
                }

                if (segmentedDamage is not null
                    && edge.BridgeStructureId != 0UL
                    && segmentedDamage.TryGetSegmentedState(edge.BridgeStructureId, out SegmentedStructureSnapshot snap)
                    && snap.HasAnyCollapsedSection)
                {
                    continue;
                }

                ref readonly RoadNode nextNode = ref _graph.GetNode(neighbor);
                double de = nextNode.EastMeters - curNode.EastMeters;
                double dn = nextNode.NorthMeters - curNode.NorthMeters;
                double d = DeterministicMath.Sqrt(de * de + dn * dn);
                if (d < 1.0)
                {
                    continue;
                }

                double te = de / d;
                double tn = dn / d;
                double dot = te * dirE + tn * dirN;
                if (edgeCount > 0 && dot < 0.15)
                {
                    continue;
                }

                double classBonus = edge.RoadClass switch
                {
                    RoadClass.Primary => 0.35,
                    RoadClass.Secondary => 0.20,
                    _ => 0.0,
                };
                double score = dot + classBonus;
                if (score > bestScore)
                {
                    bestScore = score;
                    bestAdj = a;
                    bestDirE = te;
                    bestDirN = tn;
                }
            }

            if (bestAdj < 0)
            {
                break;
            }

            int chosenEdge = _adjEdge[bestAdj];
            bool chosenFwd = _adjForward[bestAdj];
            int chosenNext = _adjNeighbor[bestAdj];
            edgeIndicesOut[edgeCount] = chosenEdge;
            edgeForwardOut[edgeCount] = chosenFwd;
            edgeCount++;
            totalLengthM += _graph.GetEdge(chosenEdge).LengthMeters;
            cur = chosenNext;
            _seenGen[cur] = _generation;
            dirE = bestDirE;
            dirN = bestDirN;
        }

        return edgeCount >= 1 && totalLengthM >= minLengthM;
    }

    private bool Reconstruct(
        int goalNode,
        Span<int> edgeIndicesOut,
        Span<bool> edgeForwardOut,
        out int edgeCount,
        out double totalLengthM)
    {
        totalLengthM = _distMeters[goalNode];
        int count = 0;
        int cur = goalNode;
        while (_cameFromNode[cur] >= 0)
        {
            count++;
            cur = _cameFromNode[cur];
        }

        if (count > edgeIndicesOut.Length || count > edgeForwardOut.Length)
        {
            edgeCount = 0;
            return false;
        }

        cur = goalNode;
        for (int idx = count - 1; idx >= 0; idx--)
        {
            edgeIndicesOut[idx] = _cameFromEdge[cur];
            edgeForwardOut[idx] = _cameFromForward[cur];
            cur = _cameFromNode[cur];
        }

        edgeCount = count;
        return true;
    }

    private static double Heuristic(in RoadNode a, in RoadNode b)
    {
        double de = b.EastMeters - a.EastMeters;
        double dn = b.NorthMeters - a.NorthMeters;
        return DeterministicMath.Sqrt(de * de + dn * dn);
    }

    private void HeapPush(int node, double f)
    {
        int i = _heapCount++;
        _heapNode[i] = node;
        _heapF[i] = f;
        _heapPos[node] = i;
        SiftUp(i);
    }

    private int HeapPop()
    {
        int minNode = _heapNode[0];
        _heapCount--;
        if (_heapCount > 0)
        {
            int lastNode = _heapNode[_heapCount];
            double lastF = _heapF[_heapCount];
            _heapNode[0] = lastNode;
            _heapF[0] = lastF;
            _heapPos[lastNode] = 0;
            SiftDown(0);
        }

        return minNode;
    }

    private void HeapDecreaseKey(int node, double newF)
    {
        int i = _heapPos[node];
        if (i >= 0 && i < _heapCount && newF < _heapF[i])
        {
            _heapF[i] = newF;
            SiftUp(i);
        }
    }

    private void SiftUp(int i)
    {
        while (i > 0)
        {
            int parent = (i - 1) >> 1;
            if (_heapF[i] >= _heapF[parent])
            {
                break;
            }

            Swap(i, parent);
            i = parent;
        }
    }

    private void SiftDown(int i)
    {
        while (true)
        {
            int left = (i << 1) + 1;
            int right = left + 1;
            int smallest = i;
            if (left < _heapCount && _heapF[left] < _heapF[smallest]) smallest = left;
            if (right < _heapCount && _heapF[right] < _heapF[smallest]) smallest = right;
            if (smallest == i) break;
            Swap(i, smallest);
            i = smallest;
        }
    }

    private void Swap(int a, int b)
    {
        int nodeA = _heapNode[a];
        int nodeB = _heapNode[b];
        double fA = _heapF[a];
        double fB = _heapF[b];
        _heapNode[a] = nodeB;
        _heapNode[b] = nodeA;
        _heapF[a] = fB;
        _heapF[b] = fA;
        _heapPos[nodeB] = a;
        _heapPos[nodeA] = b;
    }
}
