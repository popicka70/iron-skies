using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Read-only, engine-free runtime representation of an <c>ISRN</c> v1 continental railway
/// graph with CSR adjacency, arc-length edge sampling, and moving-average grade smoothing
/// (Spec 0062, ADR-0032). Zero allocations on every query.
/// </summary>
public sealed class RailNetworkGraph
{
    public const int GradeSmoothHalfWindow = 2;
    public const double GradeSampleStepM = 20.0;
    public const double RailBedSmoothStepM = 2.0;
    private const double SpatialCellSizeM = 4_000.0;
    private const double InvSpatialCellSize = 1.0 / SpatialCellSizeM;
    private const long EmptyCellKey = long.MinValue;

    private readonly RailNode[] _nodes;
    private readonly RailEdge[] _edges;
    private readonly double[] _vertexEastM;
    private readonly double[] _vertexNorthM;
    private readonly double[] _vertexArcM;
    private readonly RailYardRecord[] _yards;
    private readonly uint[] _csrOffsets;
    private readonly RailCsrEdgeRef[] _csrRefs;
    private readonly Dictionary<ulong, int> _edgeById;
    private readonly long[] _gridCellKeys;
    private readonly int[] _gridBucketStart;
    private readonly int[] _gridBucketCount;
    private readonly int[] _gridNodeIndices;
    private readonly int _gridMask;

    private readonly long[] _edgeGridCellKeys;
    private readonly int[] _edgeGridBucketStart;
    private readonly int[] _edgeGridBucketCount;
    private readonly int[] _edgeGridIndices;
    private readonly int _edgeGridMask;

    /// <summary>Per edge: 0 not asked yet, 1 no mapped water near, 2 maybe. Tracks and water never move.</summary>
    private readonly byte[] _edgeWater;
    private IMappedWater? _edgeWaterSource;

    public RailNetworkGraph(RailNetworkData data)
    {
        ArgumentNullException.ThrowIfNull(data);
        _nodes = data.Nodes;
        _edges = data.Edges;
        _vertexEastM = data.VertexEastM;
        _edgeWater = new byte[data.Edges.Length];
        _vertexNorthM = data.VertexNorthM;
        _yards = data.Yards;
        _csrOffsets = data.CsrOffsets;
        _csrRefs = data.CsrEdgeRefs;
        SourcePinFingerprint = data.SourcePinFingerprint;

        _vertexArcM = new double[_vertexEastM.Length];
        _edgeById = new Dictionary<ulong, int>(_edges.Length);
        for (int i = 0; i < _edges.Length; i++)
        {
            ref readonly RailEdge e = ref _edges[i];
            _edgeById[e.EdgeId] = i;

            int first = (int)e.FirstVertexIndex;
            double run = 0.0;
            if (e.VertexCount > 0)
            {
                _vertexArcM[first] = 0.0;
            }

            for (int k = 1; k < e.VertexCount; k++)
            {
                int prev = first + k - 1;
                int cur = first + k;
                double de = _vertexEastM[cur] - _vertexEastM[prev];
                double dn = _vertexNorthM[cur] - _vertexNorthM[prev];
                run += DeterministicMath.Sqrt(de * de + dn * dn);
                _vertexArcM[cur] = run;
            }
        }

        BuildSpatialNodeGrid(
            _nodes,
            out _gridCellKeys,
            out _gridBucketStart,
            out _gridBucketCount,
            out _gridNodeIndices,
            out _gridMask);

        BuildSpatialEdgeGrid(
            _edges,
            _vertexEastM,
            _vertexNorthM,
            out _edgeGridCellKeys,
            out _edgeGridBucketStart,
            out _edgeGridBucketCount,
            out _edgeGridIndices,
            out _edgeGridMask);
    }

    public ulong SourcePinFingerprint { get; }
    public int NodeCount => _nodes.Length;
    public int EdgeCount => _edges.Length;
    public int YardCount => _yards.Length;
    public ReadOnlySpan<RailNode> Nodes => _nodes;
    public ReadOnlySpan<RailEdge> Edges => _edges;
    public ReadOnlySpan<RailYardRecord> Yards => _yards;
    public ReadOnlySpan<uint> CsrOffsets => _csrOffsets;
    public ReadOnlySpan<RailCsrEdgeRef> CsrRefs => _csrRefs;

    public bool TryFindEdgeIndex(ulong edgeId, out int edgeIndex) =>
        _edgeById.TryGetValue(edgeId, out edgeIndex);

    public ref readonly RailNode GetNode(int nodeIndex) => ref _nodes[nodeIndex];

    public ref readonly RailEdge GetEdge(int edgeIndex) => ref _edges[edgeIndex];

    public ReadOnlySpan<RailCsrEdgeRef> GetAdjacentEdges(int nodeIndex)
    {
        uint start = _csrOffsets[nodeIndex];
        uint end = _csrOffsets[nodeIndex + 1];
        return _csrRefs.AsSpan((int)start, (int)(end - start));
    }

    public int GetOtherNodeIndex(int edgeIndex, int nodeIndex)
    {
        ref readonly RailEdge e = ref _edges[edgeIndex];
        return (int)e.StartNodeIndex == nodeIndex ? (int)e.EndNodeIndex : (int)e.StartNodeIndex;
    }

    /// <summary>Zero-allocation nearest-node search restricted by gauge.</summary>
    public int FindNearestNode(double eastM, double northM, ushort gaugeMm, double maxDistanceM)
    {
        if (_nodes.Length == 0 || maxDistanceM < 0.0 || !double.IsFinite(eastM) || !double.IsFinite(northM))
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
                        if (gaugeMm != 0 && _nodes[i].GaugeMm != gaugeMm)
                        {
                            continue;
                        }

                        double de = _nodes[i].EastM - eastM;
                        double dn = _nodes[i].NorthM - northM;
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

        for (int i = 0; i < _nodes.Length; i++)
        {
            if (gaugeMm != 0 && _nodes[i].GaugeMm != gaugeMm)
            {
                continue;
            }

            double de = _nodes[i].EastM - eastM;
            double dn = _nodes[i].NorthM - northM;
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
        RailNode[] nodes,
        out long[] keys,
        out int[] bucketStart,
        out int[] bucketCount,
        out int[] nodeIndices,
        out int mask)
    {
        int n = nodes.Length;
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

        mask = tableSize - 1;
        keys = new long[tableSize];
        bucketCount = new int[tableSize];
        Array.Fill(keys, EmptyCellKey);
        int occupied = 0;
        var nodeSlots = new int[n];

        for (int i = 0; i < n; i++)
        {
            int cx = (int)DeterministicMath.Floor(nodes[i].EastM * InvSpatialCellSize);
            int cy = (int)DeterministicMath.Floor(nodes[i].NorthM * InvSpatialCellSize);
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

    internal bool HasSpatialEdgeGrid => _edgeGridCellKeys.Length > 0;

    internal static void BoundsToCellRange(
        double minEastM,
        double minNorthM,
        double maxEastM,
        double maxNorthM,
        out int minCx,
        out int maxCx,
        out int minCy,
        out int maxCy)
    {
        minCx = (int)DeterministicMath.Floor(minEastM * InvSpatialCellSize);
        maxCx = (int)DeterministicMath.Floor(maxEastM * InvSpatialCellSize);
        minCy = (int)DeterministicMath.Floor(minNorthM * InvSpatialCellSize);
        maxCy = (int)DeterministicMath.Floor(maxNorthM * InvSpatialCellSize);
    }

    internal ReadOnlySpan<int> GetEdgeGridCell(int cx, int cy)
    {
        if (_edgeGridCellKeys.Length == 0)
        {
            return ReadOnlySpan<int>.Empty;
        }

        long key = PackCellKey(cx, cy);
        int slot = HashCellKey(key) & _edgeGridMask;
        while (true)
        {
            long k = _edgeGridCellKeys[slot];
            if (k == key)
            {
                return _edgeGridIndices.AsSpan(_edgeGridBucketStart[slot], _edgeGridBucketCount[slot]);
            }

            if (k == EmptyCellKey)
            {
                return ReadOnlySpan<int>.Empty;
            }

            slot = (slot + 1) & _edgeGridMask;
        }
    }

    private static void BuildSpatialEdgeGrid(
        RailEdge[] edges,
        double[] vertexEastM,
        double[] vertexNorthM,
        out long[] keys,
        out int[] bucketStart,
        out int[] bucketCount,
        out int[] edgeIndices,
        out int mask)
    {
        int m = edges.Length;
        if (m == 0)
        {
            keys = Array.Empty<long>();
            bucketStart = Array.Empty<int>();
            bucketCount = Array.Empty<int>();
            edgeIndices = Array.Empty<int>();
            mask = 0;
            return;
        }

        // Compute per-edge cell ranges once from polyline vertices.
        var minCxs = new int[m];
        var maxCxs = new int[m];
        var minCys = new int[m];
        var maxCys = new int[m];
        int totalPairs = 0;

        for (int i = 0; i < m; i++)
        {
            ref readonly RailEdge e = ref edges[i];
            int first = (int)e.FirstVertexIndex;
            int count = e.VertexCount;
            if (count < 2)
            {
                maxCxs[i] = -1;
                minCxs[i] = 0;
                continue;
            }

            double minE = vertexEastM[first];
            double maxE = minE;
            double minN = vertexNorthM[first];
            double maxN = minN;
            for (int k = 1; k < count; k++)
            {
                double vx = vertexEastM[first + k];
                double vy = vertexNorthM[first + k];
                if (vx < minE) minE = vx;
                if (vx > maxE) maxE = vx;
                if (vy < minN) minN = vy;
                if (vy > maxN) maxN = vy;
            }

            int x0 = (int)DeterministicMath.Floor(minE * InvSpatialCellSize);
            int x1 = (int)DeterministicMath.Floor(maxE * InvSpatialCellSize);
            int y0 = (int)DeterministicMath.Floor(minN * InvSpatialCellSize);
            int y1 = (int)DeterministicMath.Floor(maxN * InvSpatialCellSize);
            minCxs[i] = x0;
            maxCxs[i] = x1;
            minCys[i] = y0;
            maxCys[i] = y1;
            totalPairs += (x1 - x0 + 1) * (y1 - y0 + 1);
        }

        if (totalPairs == 0)
        {
            keys = Array.Empty<long>();
            bucketStart = Array.Empty<int>();
            bucketCount = Array.Empty<int>();
            edgeIndices = Array.Empty<int>();
            mask = 0;
            return;
        }

        int tableSize = 64;
        int minTable = System.Math.Max(64, m / 2);
        while (tableSize < minTable && tableSize < (1 << 22))
        {
            tableSize <<= 1;
        }

        mask = tableSize - 1;
        keys = new long[tableSize];
        bucketCount = new int[tableSize];
        Array.Fill(keys, EmptyCellKey);
        int occupied = 0;

        for (int i = 0; i < m; i++)
        {
            int x0 = minCxs[i];
            int x1 = maxCxs[i];
            if (x1 < x0) continue;
            int y0 = minCys[i];
            int y1 = maxCys[i];
            bool grew = false;
            for (int cy = y0; cy <= y1 && !grew; cy++)
            {
                for (int cx = x0; cx <= x1; cx++)
                {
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
                            tableSize <<= 1;
                            mask = tableSize - 1;
                            keys = new long[tableSize];
                            bucketCount = new int[tableSize];
                            Array.Fill(keys, EmptyCellKey);
                            occupied = 0;
                            i = -1;
                            grew = true;
                            break;
                        }
                    }

                    bucketCount[slot]++;
                }
            }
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
        edgeIndices = new int[running];
        for (int i = 0; i < m; i++)
        {
            int x0 = minCxs[i];
            int x1 = maxCxs[i];
            if (x1 < x0) continue;
            int y0 = minCys[i];
            int y1 = maxCys[i];
            for (int cy = y0; cy <= y1; cy++)
            {
                for (int cx = x0; cx <= x1; cx++)
                {
                    long key = PackCellKey(cx, cy);
                    int slot = HashCellKey(key) & mask;
                    while (keys[slot] != key)
                    {
                        slot = (slot + 1) & mask;
                    }

                    edgeIndices[cursor[slot]++] = i;
                }
            }
        }
    }

    /// <summary>Zero-allocation arc-length position/tangent sample along an edge.</summary>
    public void SampleEdge(int edgeIndex, double distanceM, out RailEdgeSample sample)
    {
        ref readonly RailEdge e = ref _edges[edgeIndex];
        int first = (int)e.FirstVertexIndex;
        int count = e.VertexCount;
        if (count < 2)
        {
            double px = count == 1 ? _vertexEastM[first] : _nodes[e.StartNodeIndex].EastM;
            double py = count == 1 ? _vertexNorthM[first] : _nodes[e.StartNodeIndex].NorthM;
            sample = new RailEdgeSample(px, py, 1.0, 0.0, 0.0, e.Flags);
            return;
        }

        double maxS = _vertexArcM[first + count - 1];
        double s = DeterministicMath.Clamp(distanceM, 0.0, maxS);

        int lo = 0;
        int hi = count - 2;
        while (lo < hi)
        {
            int mid = (lo + hi) >> 1;
            if (_vertexArcM[first + mid + 1] < s)
            {
                lo = mid + 1;
            }
            else
            {
                hi = mid;
            }
        }

        int i0 = first + lo;
        int i1 = i0 + 1;
        double s0 = _vertexArcM[i0];
        double s1 = _vertexArcM[i1];
        double segLen = s1 - s0;
        double t = segLen > 1e-9 ? DeterministicMath.Clamp((s - s0) / segLen, 0.0, 1.0) : 0.0;

        double east = _vertexEastM[i0] + (_vertexEastM[i1] - _vertexEastM[i0]) * t;
        double north = _vertexNorthM[i0] + (_vertexNorthM[i1] - _vertexNorthM[i0]) * t;
        double dx = _vertexEastM[i1] - _vertexEastM[i0];
        double dy = _vertexNorthM[i1] - _vertexNorthM[i0];
        double invLen = segLen > 1e-9 ? 1.0 / segLen : 0.0;
        sample = new RailEdgeSample(
            east,
            north,
            segLen > 1e-9 ? dx * invLen : 1.0,
            segLen > 1e-9 ? dy * invLen : 0.0,
            s,
            e.Flags);
    }

    /// <summary>
    /// Longitudinal rail-bed elevation, averaged over a short window so cars do not jolt at
    /// grade breaks (ADR-0032). Open track follows <see cref="RailBed"/>, the level the visible
    /// rails are laid at (spec 0069). Bridge edges keep the wide window plus water clearance.
    /// </summary>
    public double SampleSmoothedElevation(
        int edgeIndex,
        double distanceM,
        IGroundSurface ground,
        IWaterSurfaceProvider? water = null)
    {
        ref readonly RailEdge e = ref _edges[edgeIndex];
        if (!e.IsBridge)
        {
            SampleEdge(edgeIndex, DeterministicMath.Clamp(distanceM, 0.0, e.LengthM), out RailEdgeSample middle);
            RailBed bed = ground is IMappedWater mapped && EdgeMayTouchWater(edgeIndex, mapped)
                ? RailBed.Around(ground, middle.EastM, middle.NorthM, GradeSmoothHalfWindow * RailBedSmoothStepM)
                : RailBed.OnDryGround;
            double total = 0.0;
            for (int k = -GradeSmoothHalfWindow; k <= GradeSmoothHalfWindow; k++)
            {
                double sk = DeterministicMath.Clamp(distanceM + k * RailBedSmoothStepM, 0.0, e.LengthM);
                SampleEdge(edgeIndex, sk, out RailEdgeSample pt);
                total += bed.HeightAt(ground, pt.EastM, pt.NorthM);
            }

            return total / (2 * GradeSmoothHalfWindow + 1);
        }

        const int bridgeSamples = 9;
        const double railLiftM = 0.60;
        double clampedS = DeterministicMath.Clamp(distanceM, 0.0, e.LengthM);
        SampleEdge(edgeIndex, clampedS, out RailEdgeSample queryPt);

        Span<double> sampleE = stackalloc double[bridgeSamples];
        Span<double> sampleN = stackalloc double[bridgeSamples];
        Span<double> sampleAlong = stackalloc double[bridgeSamples];
        for (int i = 0; i < bridgeSamples; i++)
        {
            double along = e.LengthM * i / (bridgeSamples - 1);
            SampleEdge(edgeIndex, along, out RailEdgeSample pt);
            sampleE[i] = pt.EastM;
            sampleN[i] = pt.NorthM;
            sampleAlong[i] = along;
        }

        // Match tools/mapgen/network.py bridge_type() + BridgeGeometry.RendererThicknessMeters() for rail bridges.
        double thicknessM = e.LengthM < 25.0 ? 0.9 : (e.LengthM < 40.0 ? 1.7 : 1.0);
        double t = e.LengthM > 1e-6 ? clampedS / e.LengthM : 0.0;
        double deckTopY = BridgeGeometry.SampleBridgeDeckTopElevation(
            t,
            queryPt.EastM,
            queryPt.NorthM,
            e.LengthM,
            railLiftM,
            thicknessM,
            isRail: true,
            sampleE,
            sampleN,
            sampleAlong,
            ground,
            water);

        // TrainRenderer adds +RailDamageVisual.RailheadHeightM (0.60 m) to car.WorldPosition.Z.
        return deckTopY - railLiftM;
    }

    private bool EdgeMayTouchWater(int edgeIndex, IMappedWater water)
    {
        if (!ReferenceEquals(_edgeWaterSource, water))
        {
            _edgeWaterSource = water;
            Array.Clear(_edgeWater);
        }

        if (_edgeWater[edgeIndex] == 0)
        {
            ref readonly RailEdge e = ref _edges[edgeIndex];
            double minE = double.PositiveInfinity, minN = minE, maxE = double.NegativeInfinity, maxN = maxE;
            for (int i = 0; i < e.VertexCount; i++)
            {
                double east = _vertexEastM[e.FirstVertexIndex + i], north = _vertexNorthM[e.FirstVertexIndex + i];
                minE = DeterministicMath.Min(minE, east);
                maxE = DeterministicMath.Max(maxE, east);
                minN = DeterministicMath.Min(minN, north);
                maxN = DeterministicMath.Max(maxN, north);
            }

            const double reach = RailBed.WaterReachM;
            _edgeWater[edgeIndex] = water.MayHoldMappedWater(minE - reach, minN - reach, maxE + reach, maxN + reach)
                ? (byte)2
                : (byte)1;
        }

        return _edgeWater[edgeIndex] == 2;
    }

    /// <summary>Shortest Euclidean distance in the horizontal plane from a point to an edge polyline.</summary>
    public double DistanceToEdgeMeters(int edgeIndex, double eastM, double northM, out double closestDistanceM)
    {
        ref readonly RailEdge e = ref _edges[edgeIndex];
        int first = (int)e.FirstVertexIndex;
        int count = e.VertexCount;
        closestDistanceM = 0.0;
        if (count < 2)
        {
            return double.PositiveInfinity;
        }

        double bestD2 = double.PositiveInfinity;
        double bestS = 0.0;
        for (int k = 0; k < count - 1; k++)
        {
            int i0 = first + k;
            int i1 = i0 + 1;
            double ax = _vertexEastM[i0];
            double ay = _vertexNorthM[i0];
            double bx = _vertexEastM[i1];
            double by = _vertexNorthM[i1];
            double abx = bx - ax;
            double aby = by - ay;
            double len2 = abx * abx + aby * aby;
            double t = len2 > 1e-12
                ? DeterministicMath.Clamp(((eastM - ax) * abx + (northM - ay) * aby) / len2, 0.0, 1.0)
                : 0.0;
            double cx = ax + abx * t;
            double cy = ay + aby * t;
            double dx = eastM - cx;
            double dy = northM - cy;
            double d2 = dx * dx + dy * dy;
            if (d2 < bestD2)
            {
                bestD2 = d2;
                bestS = _vertexArcM[i0] + (_vertexArcM[i1] - _vertexArcM[i0]) * t;
            }
        }

        closestDistanceM = bestS;
        return DeterministicMath.Sqrt(bestD2);
    }
}
