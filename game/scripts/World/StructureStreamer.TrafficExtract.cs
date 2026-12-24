using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

public sealed partial class StructureStreamer
{
    private const double ExtractMaxRuntimeRadiusM = 65_000.0;

    /// <summary>
    /// Discovers pre-baked regional traffic sidecars (e.g. <c>roads.isrd</c> or <c>rail.isrn</c>)
    /// located alongside installed structure regions overlapping <paramref name="radiusM"/>.
    /// Safe in both dev runs and exported <c>.pck</c> builds.
    /// </summary>
    internal List<string> FindOverlappingTrafficSidecars(
        string fileName,
        double focusEastM,
        double focusNorthM,
        double radiusM)
    {
        var result = new List<string>();
        if (_regions.Length == 0 || _blockSize <= 0.0)
        {
            return result;
        }

        var regionSeen = new HashSet<int>();
        int x0 = (int)Math.Floor((focusEastM - radiusM) / _blockSize);
        int x1 = (int)Math.Floor((focusEastM + radiusM) / _blockSize);
        int y0 = (int)Math.Floor((focusNorthM - radiusM) / _blockSize);
        int y1 = (int)Math.Floor((focusNorthM + radiusM) / _blockSize);

        // Coarse stride of 2 blocks (16 km) is exact enough to find every overlapping region fast.
        for (int y = y0; y <= y1; y += 2)
        for (int x = x0; x <= x1; x += 2)
        {
            if (!_blockCatalog.TryGetEntries(Key(Kind.Block, x, y),
                    out ReadOnlySpan<CompactStructureCatalog.EntryRef> entries))
            {
                continue;
            }

            for (int i = 0; i < entries.Length; i++)
            {
                regionSeen.Add(entries[i].RegionIndex);
            }
        }

        var pathSeen = new HashSet<string>(StringComparer.Ordinal);
        foreach (int rIdx in regionSeen)
        {
            if ((uint)rIdx >= (uint)_regions.Length)
            {
                continue;
            }

            string dir = _regions[rIdx].Directory.TrimEnd('/');
            string parent = dir.EndsWith("/structures", StringComparison.OrdinalIgnoreCase)
                ? dir[..^"/structures".Length]
                : dir;
            string candidate = $"{parent}/traffic/{fileName}";
            if (pathSeen.Add(candidate) && FileAccess.FileExists(candidate))
            {
                result.Add(candidate);
            }
        }

        return result;
    }

    /// <summary>
    /// Runtime fallback extracting a local <see cref="RoadNetworkGraph"/> from indexed 8 km
    /// <see cref="StructureCell"/> blocks when pre-baked <c>roads.isrd</c> sidecars are absent.
    /// Uses <see cref="ReadStructureFileBytes"/> so exported <c>.pck</c> builds work seamlessly.
    /// </summary>
    internal RoadNetworkGraph? ExtractLocalRoadGraph(
        double focusEastM,
        double focusNorthM,
        double radiusM,
        bool includeTertiary = true)
    {
        if (_regions.Length == 0 || _blockSize <= 0.0)
        {
            return null;
        }

        double effR = Math.Min(radiusM, ExtractMaxRuntimeRadiusM);
        double rSq = effR * effR;
        int x0 = (int)Math.Floor((focusEastM - effR) / _blockSize);
        int x1 = (int)Math.Floor((focusEastM + effR) / _blockSize);
        int y0 = (int)Math.Floor((focusNorthM - effR) / _blockSize);
        int y1 = (int)Math.Floor((focusNorthM + effR) / _blockSize);

        var nodeMap = new Dictionary<ulong, uint>(4096);
        var nodes = new List<RoadNode>(4096);
        var edges = new List<RoadEdge>(8192);
        var vertices = new List<RoadVertex>(32768);
        ulong nextEdgeId = 1UL;

        uint InternNode(double eM, double nM, byte kind)
        {
            ulong nid = HashQuantized(eM, nM, 0);
            if (nodeMap.TryGetValue(nid, out uint existing))
            {
                return existing;
            }

            uint idx = (uint)nodes.Count;
            nodeMap[nid] = idx;
            nodes.Add(new RoadNode(nid, eM, nM, kind));
            return idx;
        }

        for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++)
        {
            double cx = (x + 0.5) * _blockSize;
            double cy = (y + 0.5) * _blockSize;
            if ((cx - focusEastM) * (cx - focusEastM) + (cy - focusNorthM) * (cy - focusNorthM) > rSq + _blockSize * _blockSize)
            {
                continue;
            }

            if (!_blockCatalog.TryGetEntries(Key(Kind.Block, x, y),
                    out ReadOnlySpan<CompactStructureCatalog.EntryRef> entries))
            {
                continue;
            }

            double originE = x * _blockSize;
            double originN = y * _blockSize;
            for (int ei = 0; ei < entries.Length; ei++)
            {
                CompactStructureCatalog.EntryRef entry = entries[ei];
                string path = $"{_regions[entry.RegionIndex].Directory}/{_blockCatalog.ResolveRelativePath(in entry, true)}";
                byte[]? bytes = ReadStructureFileBytes(path);
                if (bytes is null || bytes.Length == 0)
                {
                    continue;
                }

                StructureCell.Data data = StructureCell.Decode(bytes);
                for (int li = 0; li < data.Lines.Length; li++)
                {
                    StructureCell.Line line = data.Lines[li];
                    if (line.Points.Length < 4)
                    {
                        continue;
                    }

                    RoadClass rc;
                    if (line.Kind == StructureCell.LineKind.Primary) rc = RoadClass.Primary;
                    else if (line.Kind == StructureCell.LineKind.Secondary) rc = RoadClass.Secondary;
                    else if (includeTertiary && line.Kind == StructureCell.LineKind.Tertiary) rc = RoadClass.Tertiary;
                    else continue;

                    int ptCount = line.Points.Length / 2;
                    if (ptCount < 2 || ptCount > ushort.MaxValue)
                    {
                        continue;
                    }

                    double sE = originE + line.Points[0];
                    double sN = originN + line.Points[1];
                    double eE = originE + line.Points[(ptCount - 1) * 2];
                    double eN = originN + line.Points[(ptCount - 1) * 2 + 1];
                    bool isBridge = (line.Flags & StructureCell.LineBridge) != 0 && line.Bridge != StructureCell.Bridge.None;
                    ulong bridgeId = isBridge ? BridgeGeometry.ComputeCellBridgeId(x, y, line) : 0UL;
                    byte nKind = isBridge ? (byte)1 : (byte)0;
                    uint startIdx = InternNode(sE, sN, nKind);
                    uint endIdx = InternNode(eE, eN, nKind);
                    if (startIdx == endIdx)
                    {
                        continue;
                    }

                    uint vStart = (uint)vertices.Count;
                    double lengthM = 0.0;
                    double prevE = sE;
                    double prevN = sN;
                    vertices.Add(new RoadVertex(sE, sN));
                    for (int p = 1; p < ptCount; p++)
                    {
                        double pe = originE + line.Points[p * 2];
                        double pn = originN + line.Points[p * 2 + 1];
                        lengthM += DeterministicMath.Sqrt((pe - prevE) * (pe - prevE) + (pn - prevN) * (pn - prevN));
                        vertices.Add(new RoadVertex(pe, pn));
                        prevE = pe;
                        prevN = pn;
                    }

                    if (lengthM < 2.0)
                    {
                        vertices.RemoveRange((int)vStart, ptCount);
                        continue;
                    }

                    RoadEdgeFlags flags = RoadEdgeFlags.None;
                    if (isBridge) flags |= RoadEdgeFlags.Bridge;
                    if ((line.Flags & StructureCell.LineDisused) != 0) flags |= RoadEdgeFlags.Disused;

                    uint lenMm = (uint)Math.Clamp((long)Math.Round(lengthM * 1000.0), 1L, uint.MaxValue);
                    ushort widthCm = (ushort)Math.Clamp((int)Math.Round(Math.Max(3.5f, line.Width) * 100.0f), 100, 3000);
                    edges.Add(new RoadEdge(
                        nextEdgeId++, startIdx, endIdx, lenMm, vStart, (ushort)ptCount, widthCm, rc, flags, bridgeId));
                }
            }
        }

        if (edges.Count == 0)
        {
            return null;
        }

        return new RoadNetworkGraph(nodes.ToArray(), edges.ToArray(), vertices.ToArray());
    }

    /// <summary>
    /// Runtime fallback extracting a local <see cref="RailNetworkGraph"/> from indexed 8 km
    /// <see cref="StructureCell"/> blocks when no regional <c>.isrn</c> covers the spawn area.
    /// </summary>
    internal RailNetworkGraph? ExtractLocalRailGraph(
        double focusEastM,
        double focusNorthM,
        double radiusM)
    {
        if (_regions.Length == 0 || _blockSize <= 0.0)
        {
            return null;
        }

        double effR = Math.Min(radiusM, ExtractMaxRuntimeRadiusM);
        double rSq = effR * effR;
        int x0 = (int)Math.Floor((focusEastM - effR) / _blockSize);
        int x1 = (int)Math.Floor((focusEastM + effR) / _blockSize);
        int y0 = (int)Math.Floor((focusNorthM - effR) / _blockSize);
        int y1 = (int)Math.Floor((focusNorthM + effR) / _blockSize);

        var nodeMap = new Dictionary<ulong, uint>(2048);
        var nodes = new List<RailNode>(2048);
        var edges = new List<RailEdge>(4096);
        var vEast = new List<double>(16384);
        var vNorth = new List<double>(16384);
        ulong nextEdgeId = 1UL;

        uint InternRailNode(double eM, double nM, ushort gaugeMm)
        {
            ulong nid = HashQuantized(eM, nM, gaugeMm);
            if (nodeMap.TryGetValue(nid, out uint existing))
            {
                return existing;
            }

            uint idx = (uint)nodes.Count;
            nodeMap[nid] = idx;
            nodes.Add(new RailNode(nid, eM, nM, RailNodeKind.Endpoint, 1, gaugeMm));
            return idx;
        }

        for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++)
        {
            double cx = (x + 0.5) * _blockSize;
            double cy = (y + 0.5) * _blockSize;
            if ((cx - focusEastM) * (cx - focusEastM) + (cy - focusNorthM) * (cy - focusNorthM) > rSq + _blockSize * _blockSize)
            {
                continue;
            }

            if (!_blockCatalog.TryGetEntries(Key(Kind.Block, x, y),
                    out ReadOnlySpan<CompactStructureCatalog.EntryRef> entries))
            {
                continue;
            }

            double originE = x * _blockSize;
            double originN = y * _blockSize;
            for (int ei = 0; ei < entries.Length; ei++)
            {
                CompactStructureCatalog.EntryRef entry = entries[ei];
                string path = $"{_regions[entry.RegionIndex].Directory}/{_blockCatalog.ResolveRelativePath(in entry, true)}";
                byte[]? bytes = ReadStructureFileBytes(path);
                if (bytes is null || bytes.Length == 0)
                {
                    continue;
                }

                StructureCell.Data data = StructureCell.Decode(bytes);
                for (int li = 0; li < data.Lines.Length; li++)
                {
                    StructureCell.Line line = data.Lines[li];
                    if ((line.Kind != StructureCell.LineKind.Rail && line.Kind != StructureCell.LineKind.NarrowGauge)
                        || line.Points.Length < 4)
                    {
                        continue;
                    }

                    int ptCount = line.Points.Length / 2;
                    if (ptCount < 2 || ptCount > ushort.MaxValue)
                    {
                        continue;
                    }

                    ushort gauge = line.Kind == StructureCell.LineKind.NarrowGauge ? (ushort)1000 : (ushort)1435;
                    double sE = originE + line.Points[0];
                    double sN = originN + line.Points[1];
                    double eE = originE + line.Points[(ptCount - 1) * 2];
                    double eN = originN + line.Points[(ptCount - 1) * 2 + 1];
                    uint startIdx = InternRailNode(sE, sN, gauge);
                    uint endIdx = InternRailNode(eE, eN, gauge);
                    if (startIdx == endIdx)
                    {
                        continue;
                    }

                    uint firstV = (uint)vEast.Count;
                    double lengthM = 0.0;
                    double prevE = sE;
                    double prevN = sN;
                    vEast.Add(sE);
                    vNorth.Add(sN);
                    for (int p = 1; p < ptCount; p++)
                    {
                        double pe = originE + line.Points[p * 2];
                        double pn = originN + line.Points[p * 2 + 1];
                        lengthM += DeterministicMath.Sqrt((pe - prevE) * (pe - prevE) + (pn - prevN) * (pn - prevN));
                        vEast.Add(pe);
                        vNorth.Add(pn);
                        prevE = pe;
                        prevN = pn;
                    }

                    if (lengthM < 2.0)
                    {
                        vEast.RemoveRange((int)firstV, ptCount);
                        vNorth.RemoveRange((int)firstV, ptCount);
                        continue;
                    }

                    bool isBridge = (line.Flags & StructureCell.LineBridge) != 0 && line.Bridge != StructureCell.Bridge.None;
                    ulong bridgeId = isBridge ? BridgeGeometry.ComputeCellBridgeId(x, y, line) : 0UL;
                    RailEdgeFlags flags = RailEdgeFlags.None;
                    if (isBridge) flags |= RailEdgeFlags.Bridge;
                    if ((line.Flags & StructureCell.LineDisused) != 0) flags |= RailEdgeFlags.Disused;
                    RailTrackClass tc = gauge == 1000 ? RailTrackClass.NarrowGauge : RailTrackClass.MainlineSingle;

                    edges.Add(new RailEdge(
                        nextEdgeId++, startIdx, endIdx, firstV, (ushort)ptCount, tc, flags, gauge, 0, lengthM, 5000.0, bridgeId));
                }
            }
        }

        if (edges.Count == 0)
        {
            return null;
        }

        // Build undirected CSR adjacency + synthetic junction yards for stations.
        int nCount = nodes.Count;
        var deg = new uint[nCount];
        for (int i = 0; i < edges.Count; i++)
        {
            deg[edges[i].StartNodeIndex]++;
            deg[edges[i].EndNodeIndex]++;
        }

        var offsets = new uint[nCount + 1];
        for (int i = 0; i < nCount; i++)
        {
            offsets[i + 1] = offsets[i] + deg[i];
        }

        var csrRefs = new RailCsrEdgeRef[edges.Count * 2];
        var cursor = new uint[nCount];
        Array.Copy(offsets, cursor, nCount);
        for (int i = 0; i < edges.Count; i++)
        {
            uint s = edges[i].StartNodeIndex;
            uint e = edges[i].EndNodeIndex;
            csrRefs[cursor[s]++] = new RailCsrEdgeRef((uint)i, e);
            csrRefs[cursor[e]++] = new RailCsrEdgeRef((uint)i, s);
        }

        var yards = new List<RailYardRecord>(64);
        for (int i = 0; i < nCount && yards.Count < 128; i++)
        {
            if (deg[i] < 3 || nodes[i].GaugeMm != 1435)
            {
                continue;
            }

            RailNode rn = nodes[i];
            bool tooClose = false;
            for (int y = 0; y < yards.Count; y++)
            {
                double de = yards[y].EastM - rn.EastM;
                double dn = yards[y].NorthM - rn.NorthM;
                if (de * de + dn * dn < 4000.0 * 4000.0)
                {
                    tooClose = true;
                    break;
                }
            }

            if (tooClose)
            {
                continue;
            }

            nodes[i] = rn with { Kind = RailNodeKind.Station };
            yards.Add(new RailYardRecord(
                rn.NodeId ^ (ulong)(yards.Count + 1),
                (uint)i,
                rn.EastM,
                rn.NorthM,
                (ushort)Math.Min(8u, deg[i]),
                (ushort)Math.Min(96u, deg[i] * 12u),
                RailYardKind.Station,
                $"local-station-{yards.Count + 1}"));
        }

        return new RailNetworkGraph(new RailNetworkData
        {
            Nodes = nodes.ToArray(),
            Edges = edges.ToArray(),
            VertexEastM = vEast.ToArray(),
            VertexNorthM = vNorth.ToArray(),
            Yards = yards.ToArray(),
            CsrOffsets = offsets,
            CsrEdgeRefs = csrRefs,
            SourcePinFingerprint = 0x5241_494C_4C4F_4341UL,
        });
    }

    internal static RoadNetworkGraph? TryLoadRoadGraphFile(string resPath)
    {
        try
        {
            byte[] bytes = FileAccess.GetFileAsBytes(resPath);
            return bytes.Length >= RoadNetworkGraph.HeaderSize ? RoadNetworkGraph.FromBinary(bytes) : null;
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[living-world] failed to load road graph '{resPath}': {ex.Message}");
            return null;
        }
    }

    internal static RoadNetworkGraph? TryLoadAndMergeRoadGraphs(List<string> paths)
    {
        // All graphs first, then lists of the final size: a merged continent has millions of vertices,
        // and lists that grow leave several times that behind as garbage.
        var graphs = new List<RoadNetworkGraph>(paths.Count);
        int nodeTotal = 0, edgeTotal = 0, vertTotal = 0;
        for (int p = 0; p < paths.Count; p++)
        {
            RoadNetworkGraph? loaded = TryLoadRoadGraphFile(paths[p]);
            if (loaded is null || loaded.EdgeCount == 0) continue;
            graphs.Add(loaded);
            nodeTotal += loaded.NodeCount;
            edgeTotal += loaded.EdgeCount;
            for (int e = 0; e < loaded.EdgeCount; e++) vertTotal += loaded.GetEdge(e).VertexCount;
        }
        if (graphs.Count == 0) return null;
        var nodes = new List<RoadNode>(nodeTotal);
        var edges = new RoadEdge[edgeTotal];
        var verts = new RoadVertex[vertTotal];
        int edgeCount = 0, vertCount = 0;
        var nodeRemap = new Dictionary<ulong, uint>(nodeTotal);
        foreach (RoadNetworkGraph g in graphs)
        {
            var localToGlobal = new uint[g.NodeCount];
            for (int n = 0; n < g.NodeCount; n++)
            {
                ref readonly RoadNode rn = ref g.GetNode(n);
                if (!nodeRemap.TryGetValue(rn.NodeId, out uint gid))
                {
                    gid = (uint)nodes.Count;
                    nodeRemap[rn.NodeId] = gid;
                    nodes.Add(rn);
                }
                localToGlobal[n] = gid;
            }
            for (int e = 0; e < g.EdgeCount; e++)
            {
                ref readonly RoadEdge re = ref g.GetEdge(e);
                uint vStart = (uint)vertCount;
                for (int k = 0; k < re.VertexCount; k++) verts[vertCount++] = g.GetVertex((int)re.VertexStart + k);
                edges[edgeCount++] = re with { StartNode = localToGlobal[re.StartNode], EndNode = localToGlobal[re.EndNode], VertexStart = vStart };
            }
        }
        return new RoadNetworkGraph(nodes.ToArray(), edges, verts);
    }

    internal static bool HasRoadNodeWithin(RoadNetworkGraph graph, double focusE, double focusN, double radiusM)
    {
        double rSq = radiusM * radiusM;
        for (int i = 0; i < graph.NodeCount; i++)
        {
            ref readonly RoadNode n = ref graph.GetNode(i);
            double de = n.EastMeters - focusE, dn = n.NorthMeters - focusN;
            if (de * de + dn * dn <= rSq) return true;
        }
        return false;
    }

    internal static RailNetworkGraph? TryLoadRailGraphFile(string resPath)
    {
        try
        {
            byte[] bytes = FileAccess.GetFileAsBytes(resPath);
            return bytes.Length >= 12 ? new RailNetworkGraph(RailNetworkCodec.Decode(bytes)) : null;
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[living-world] failed to load rail graph '{resPath}': {ex.Message}");
            return null;
        }
    }

    internal static RailNetworkGraph? TryLoadAndMergeRailGraphs(List<string> paths)
    {
        var nodes = new List<RailNode>(16384);
        var edges = new List<RailEdge>(32768);
        var vEast = new List<double>(131072);
        var vNorth = new List<double>(131072);
        var yards = new List<RailYardRecord>(512);
        var nodeRemap = new Dictionary<ulong, uint>(16384);
        for (int p = 0; p < paths.Count; p++)
        {
            RailNetworkGraph? g = TryLoadRailGraphFile(paths[p]);
            if (g is null || g.EdgeCount == 0) continue;
            var localToGlobal = new uint[g.NodeCount];
            for (int n = 0; n < g.NodeCount; n++)
            {
                ref readonly RailNode rn = ref g.GetNode(n);
                if (!nodeRemap.TryGetValue(rn.NodeId, out uint gid))
                {
                    gid = (uint)nodes.Count;
                    nodeRemap[rn.NodeId] = gid;
                    nodes.Add(rn);
                }
                localToGlobal[n] = gid;
            }
            for (int e = 0; e < g.EdgeCount; e++)
            {
                ref readonly RailEdge re = ref g.GetEdge(e);
                uint firstV = (uint)vEast.Count;
                for (int k = 0; k < re.VertexCount; k++)
                {
                    g.SampleEdge(e, re.VertexCount > 1 ? re.LengthM * (k / (double)(re.VertexCount - 1)) : 0.0, out RailEdgeSample s);
                    vEast.Add(s.EastM);
                    vNorth.Add(s.NorthM);
                }
                edges.Add(re with { StartNodeIndex = localToGlobal[re.StartNodeIndex], EndNodeIndex = localToGlobal[re.EndNodeIndex], FirstVertexIndex = firstV });
            }
            ReadOnlySpan<RailYardRecord> gy = g.Yards;
            for (int y = 0; y < gy.Length; y++)
            {
                uint anchor = gy[y].AnchorNodeIndex < (uint)localToGlobal.Length ? localToGlobal[gy[y].AnchorNodeIndex] : 0u;
                yards.Add(gy[y] with { AnchorNodeIndex = anchor });
            }
        }
        if (edges.Count == 0) return null;
        int nCount = nodes.Count;
        var deg = new uint[nCount];
        for (int i = 0; i < edges.Count; i++) { deg[edges[i].StartNodeIndex]++; deg[edges[i].EndNodeIndex]++; }
        var offsets = new uint[nCount + 1];
        for (int i = 0; i < nCount; i++) offsets[i + 1] = offsets[i] + deg[i];
        var csrRefs = new RailCsrEdgeRef[edges.Count * 2];
        var cursor = new uint[nCount];
        Array.Copy(offsets, cursor, nCount);
        for (int i = 0; i < edges.Count; i++)
        {
            uint s = edges[i].StartNodeIndex, e = edges[i].EndNodeIndex;
            csrRefs[cursor[s]++] = new RailCsrEdgeRef((uint)i, e);
            csrRefs[cursor[e]++] = new RailCsrEdgeRef((uint)i, s);
        }
        return new RailNetworkGraph(new RailNetworkData
        {
            Nodes = nodes.ToArray(), Edges = edges.ToArray(), VertexEastM = vEast.ToArray(), VertexNorthM = vNorth.ToArray(),
            Yards = yards.ToArray(), CsrOffsets = offsets, CsrEdgeRefs = csrRefs, SourcePinFingerprint = 0x4D45_5247_5241_494CUL,
        });
    }

    internal static bool HasRailNodeWithin(RailNetworkGraph graph, double focusE, double focusN, double radiusM)
    {
        double rSq = radiusM * radiusM;
        for (int i = 0; i < graph.NodeCount; i++)
        {
            ref readonly RailNode n = ref graph.GetNode(i);
            double de = n.EastM - focusE, dn = n.NorthM - focusN;
            if (de * de + dn * dn <= rSq) return true;
        }
        return false;
    }

    private static ulong HashQuantized(double eastM, double northM, ushort extra)
    {
        const ulong fnvOffset = 14695981039346656037UL;
        const ulong fnvPrime = 1099511628211UL;
        ulong h = fnvOffset;
        ulong qe = unchecked((ulong)(long)Math.Floor(eastM * 2.0 + 0.5));
        ulong qn = unchecked((ulong)(long)Math.Floor(northM * 2.0 + 0.5));
        h = (h ^ qe) * fnvPrime;
        h = (h ^ qn) * fnvPrime;
        h = (h ^ extra) * fnvPrime;
        return h;
    }
}
