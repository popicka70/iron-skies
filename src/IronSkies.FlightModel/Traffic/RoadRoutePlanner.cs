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
    private readonly RoadNetworkGraph _graph;
    private readonly int[] _adjOffsets;
    private readonly int[] _adjEdge;
    private readonly int[] _adjNeighbor;
    private readonly bool[] _adjForward;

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
        double bestD2 = maxDistanceM * maxDistanceM;
        int bestIdx = -1;
        int n = _graph.NodeCount;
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
            if (d2 <= bestD2)
            {
                bestD2 = d2;
                bestIdx = i;
            }
        }

        return bestIdx;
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
