using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Preallocated, zero-allocation deterministic A* route planner over <see cref="RailNetworkGraph"/>
/// respecting track gauge breaks, <see cref="MissionDate"/> windows, sparse track cuts, and
/// collapsed ADR-0023 bridges (Spec 0062, ADR-0032).
/// </summary>
public sealed class RailRoutePlanner
{
    private readonly RailNetworkGraph _graph;
    private readonly double[] _gScore;
    private readonly int[] _cameFromNode;
    private readonly int[] _cameFromEdge;
    private readonly int[] _seenGen;
    private readonly int[] _closedGen;
    private readonly int[] _heapNode;
    private readonly double[] _heapF;
    private readonly int[] _heapPos;
    private int _generation;
    private int _heapCount;

    public RailRoutePlanner(RailNetworkGraph graph)
    {
        ArgumentNullException.ThrowIfNull(graph);
        _graph = graph;
        int n = graph.NodeCount;
        _gScore = new double[n];
        _cameFromNode = new int[n];
        _cameFromEdge = new int[n];
        _seenGen = new int[n];
        _closedGen = new int[n];
        _heapNode = new int[n];
        _heapF = new double[n];
        _heapPos = new int[n];
    }

    public bool TryFindRoute(
        int startNodeIndex,
        int goalNodeIndex,
        ushort requiredGaugeMm,
        RailNetworkState? state,
        ISegmentedDamageReader? segmentedDamage,
        MissionDate? missionDate,
        bool allowDisused,
        Span<int> edgeIndicesOut,
        out int edgeCount,
        out double totalLengthM)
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

        ref readonly RailNode startNode = ref _graph.GetNode(startNodeIndex);
        ref readonly RailNode goalNode = ref _graph.GetNode(goalNodeIndex);
        if (requiredGaugeMm != 0 && (startNode.GaugeMm != requiredGaugeMm || goalNode.GaugeMm != requiredGaugeMm))
        {
            return false;
        }

        if (!startNode.IsActiveOn(missionDate) || !goalNode.IsActiveOn(missionDate))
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

        _heapCount = 0;
        _seenGen[startNodeIndex] = _generation;
        _gScore[startNodeIndex] = 0.0;
        _cameFromNode[startNodeIndex] = -1;
        _cameFromEdge[startNodeIndex] = -1;
        HeapPush(startNodeIndex, Heuristic(startNode, goalNode));

        while (_heapCount > 0)
        {
            int current = HeapPop();
            if (current == goalNodeIndex)
            {
                return Reconstruct(goalNodeIndex, edgeIndicesOut, out edgeCount, out totalLengthM);
            }

            _closedGen[current] = _generation;
            double curG = _gScore[current];
            ReadOnlySpan<RailCsrEdgeRef> adj = _graph.GetAdjacentEdges(current);
            for (int i = 0; i < adj.Length; i++)
            {
                int edgeIdx = (int)adj[i].EdgeIndex;
                int neighbor = (int)adj[i].NeighborNodeIndex;
                if (_closedGen[neighbor] == _generation)
                {
                    continue;
                }

                ref readonly RailEdge edge = ref _graph.GetEdge(edgeIdx);
                if (requiredGaugeMm != 0 && edge.GaugeMm != requiredGaugeMm)
                {
                    continue;
                }

                if (!allowDisused && edge.IsDisused)
                {
                    continue;
                }

                if (!edge.IsActiveOn(missionDate))
                {
                    continue;
                }

                ref readonly RailNode nextNode = ref _graph.GetNode(neighbor);
                if (requiredGaugeMm != 0 && nextNode.GaugeMm != requiredGaugeMm)
                {
                    continue;
                }

                if (!nextNode.IsActiveOn(missionDate))
                {
                    continue;
                }

                if (state is not null && !state.IsEdgePassable(_graph, edgeIdx, segmentedDamage))
                {
                    continue;
                }

                double tentativeG = curG + edge.LengthM;
                if (_seenGen[neighbor] != _generation || tentativeG < _gScore[neighbor])
                {
                    bool alreadySeen = _seenGen[neighbor] == _generation;
                    _seenGen[neighbor] = _generation;
                    _cameFromNode[neighbor] = current;
                    _cameFromEdge[neighbor] = edgeIdx;
                    _gScore[neighbor] = tentativeG;
                    double f = tentativeG + Heuristic(nextNode, goalNode);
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

    private bool Reconstruct(int goalNode, Span<int> edgeIndicesOut, out int edgeCount, out double totalLengthM)
    {
        totalLengthM = _gScore[goalNode];
        int count = 0;
        int cur = goalNode;
        while (_cameFromNode[cur] >= 0)
        {
            count++;
            cur = _cameFromNode[cur];
        }

        if (count > edgeIndicesOut.Length)
        {
            edgeCount = 0;
            return false;
        }

        cur = goalNode;
        for (int idx = count - 1; idx >= 0; idx--)
        {
            edgeIndicesOut[idx] = _cameFromEdge[cur];
            cur = _cameFromNode[cur];
        }

        edgeCount = count;
        return true;
    }

    private static double Heuristic(in RailNode a, in RailNode b)
    {
        double de = b.EastM - a.EastM;
        double dn = b.NorthM - a.NorthM;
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
