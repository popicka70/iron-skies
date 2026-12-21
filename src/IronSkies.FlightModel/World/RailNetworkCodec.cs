using System.Buffers.Binary;
using System.IO.Compression;
using System.Text;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Binary encoder/decoder for the <c>ISRN</c> v1 continental railway graph sidecar format
/// (Spec 0062, ADR-0032). Mirrors <c>tools/mapgen/build_rail_network.py</c> byte-for-byte.
/// Keeps <see cref="StructureCell"/> v2 completely untouched.
/// </summary>
public static class RailNetworkCodec
{
    public const ushort FormatVersion = 1;
    public const ushort FlagZlibCompressed = 1;

    private const int EnvelopeBytes = 12;
    private const int HeaderBytes = 32;
    private const int NodeBytes = 36;
    private const int EdgeBytes = 60;
    private const int VertexBytes = 8;
    private const int YardHeaderBytes = 36;
    private const int CsrRefBytes = 8;

    private static ReadOnlySpan<byte> Magic => "ISRN"u8;

    public static byte[] Encode(RailNetworkData data, bool compress = true)
    {
        ArgumentNullException.ThrowIfNull(data);
        int nodeCount = data.Nodes.Length;
        int edgeCount = data.Edges.Length;
        int vertexCount = data.VertexEastM.Length;
        if (data.VertexNorthM.Length != vertexCount)
        {
            throw new ArgumentException("VertexEastM and VertexNorthM lengths must match.");
        }

        if (data.CsrOffsets.Length != nodeCount + 1)
        {
            throw new ArgumentException($"CsrOffsets must have length {nodeCount + 1}.");
        }

        int yardBytes = 0;
        byte[][] yardNames = new byte[data.Yards.Length][];
        for (int i = 0; i < data.Yards.Length; i++)
        {
            byte[] encoded = Encoding.UTF8.GetBytes(data.Yards[i].Name ?? string.Empty);
            if (encoded.Length > 255)
            {
                Array.Resize(ref encoded, 255);
            }

            yardNames[i] = encoded;
            yardBytes += YardHeaderBytes + encoded.Length;
        }

        int payloadSize = HeaderBytes
            + nodeCount * NodeBytes
            + edgeCount * EdgeBytes
            + vertexCount * VertexBytes
            + yardBytes
            + data.CsrOffsets.Length * sizeof(uint)
            + data.CsrEdgeRefs.Length * CsrRefBytes;

        byte[] payload = new byte[payloadSize];
        Span<byte> p = payload;
        int pos = 0;

        BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), (uint)nodeCount); pos += 4;
        BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), (uint)edgeCount); pos += 4;
        BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), (uint)vertexCount); pos += 4;
        BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), (uint)data.Yards.Length); pos += 4;
        BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), (uint)data.CsrOffsets.Length); pos += 4;
        BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), (uint)data.CsrEdgeRefs.Length); pos += 4;
        BinaryPrimitives.WriteUInt64LittleEndian(p.Slice(pos, 8), data.SourcePinFingerprint); pos += 8;

        for (int i = 0; i < nodeCount; i++)
        {
            ref readonly RailNode n = ref data.Nodes[i];
            BinaryPrimitives.WriteUInt64LittleEndian(p.Slice(pos, 8), n.NodeId); pos += 8;
            BinaryPrimitives.WriteDoubleLittleEndian(p.Slice(pos, 8), n.EastM); pos += 8;
            BinaryPrimitives.WriteDoubleLittleEndian(p.Slice(pos, 8), n.NorthM); pos += 8;
            p[pos++] = (byte)n.Kind;
            p[pos++] = n.TrackCount;
            BinaryPrimitives.WriteUInt16LittleEndian(p.Slice(pos, 2), n.GaugeMm); pos += 2;
            BinaryPrimitives.WriteInt32LittleEndian(p.Slice(pos, 4), n.ActiveFromYmd); pos += 4;
            BinaryPrimitives.WriteInt32LittleEndian(p.Slice(pos, 4), n.ActiveToYmd); pos += 4;
        }

        for (int i = 0; i < edgeCount; i++)
        {
            ref readonly RailEdge e = ref data.Edges[i];
            BinaryPrimitives.WriteUInt64LittleEndian(p.Slice(pos, 8), e.EdgeId); pos += 8;
            BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), e.StartNodeIndex); pos += 4;
            BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), e.EndNodeIndex); pos += 4;
            BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), e.FirstVertexIndex); pos += 4;
            BinaryPrimitives.WriteUInt16LittleEndian(p.Slice(pos, 2), e.VertexCount); pos += 2;
            p[pos++] = (byte)e.TrackClass;
            p[pos++] = (byte)e.Flags;
            BinaryPrimitives.WriteUInt16LittleEndian(p.Slice(pos, 2), e.GaugeMm); pos += 2;
            BinaryPrimitives.WriteUInt16LittleEndian(p.Slice(pos, 2), e.MaxGradeBasisPoints); pos += 2;
            BinaryPrimitives.WriteDoubleLittleEndian(p.Slice(pos, 8), e.LengthM); pos += 8;
            BinaryPrimitives.WriteDoubleLittleEndian(p.Slice(pos, 8), e.MinCurveRadiusM); pos += 8;
            BinaryPrimitives.WriteUInt64LittleEndian(p.Slice(pos, 8), e.BridgeStructureId); pos += 8;
            BinaryPrimitives.WriteInt32LittleEndian(p.Slice(pos, 4), e.ActiveFromYmd); pos += 4;
            BinaryPrimitives.WriteInt32LittleEndian(p.Slice(pos, 4), e.ActiveToYmd); pos += 4;
        }

        for (int i = 0; i < edgeCount; i++)
        {
            ref readonly RailEdge e = ref data.Edges[i];
            ref readonly RailNode sn = ref data.Nodes[e.StartNodeIndex];
            int first = (int)e.FirstVertexIndex;
            int vCount = e.VertexCount;
            if (first < 0 || first + vCount > vertexCount)
            {
                throw new ArgumentException($"Edge {e.EdgeId} vertex slice out of bounds.");
            }

            int vPos = HeaderBytes + nodeCount * NodeBytes + edgeCount * EdgeBytes + first * VertexBytes;
            for (int k = 0; k < vCount; k++)
            {
                int deMm = (int)RoundNearest((data.VertexEastM[first + k] - sn.EastM) * 1000.0);
                int dnMm = (int)RoundNearest((data.VertexNorthM[first + k] - sn.NorthM) * 1000.0);
                BinaryPrimitives.WriteInt32LittleEndian(p.Slice(vPos, 4), deMm); vPos += 4;
                BinaryPrimitives.WriteInt32LittleEndian(p.Slice(vPos, 4), dnMm); vPos += 4;
            }
        }

        pos = HeaderBytes + nodeCount * NodeBytes + edgeCount * EdgeBytes + vertexCount * VertexBytes;
        for (int i = 0; i < data.Yards.Length; i++)
        {
            RailYardRecord y = data.Yards[i];
            byte[] name = yardNames[i];
            BinaryPrimitives.WriteUInt64LittleEndian(p.Slice(pos, 8), y.YardId); pos += 8;
            BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), y.AnchorNodeIndex); pos += 4;
            BinaryPrimitives.WriteDoubleLittleEndian(p.Slice(pos, 8), y.EastM); pos += 8;
            BinaryPrimitives.WriteDoubleLittleEndian(p.Slice(pos, 8), y.NorthM); pos += 8;
            BinaryPrimitives.WriteUInt16LittleEndian(p.Slice(pos, 2), y.SidingCount); pos += 2;
            BinaryPrimitives.WriteUInt16LittleEndian(p.Slice(pos, 2), y.CapacityCars); pos += 2;
            p[pos++] = (byte)y.Kind;
            p[pos++] = (byte)name.Length;
            BinaryPrimitives.WriteUInt16LittleEndian(p.Slice(pos, 2), 0); pos += 2;
            name.CopyTo(p.Slice(pos, name.Length));
            pos += name.Length;
        }

        for (int i = 0; i < data.CsrOffsets.Length; i++)
        {
            BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), data.CsrOffsets[i]); pos += 4;
        }

        for (int i = 0; i < data.CsrEdgeRefs.Length; i++)
        {
            ref readonly RailCsrEdgeRef r = ref data.CsrEdgeRefs[i];
            BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), r.EdgeIndex); pos += 4;
            BinaryPrimitives.WriteUInt32LittleEndian(p.Slice(pos, 4), r.NeighborNodeIndex); pos += 4;
        }

        byte[] body;
        ushort flags = 0;
        if (compress)
        {
            using var ms = new MemoryStream();
            using (var zlib = new ZLibStream(ms, CompressionLevel.Optimal, leaveOpen: true))
            {
                zlib.Write(payload, 0, payload.Length);
            }

            body = ms.ToArray();
            flags = FlagZlibCompressed;
        }
        else
        {
            body = payload;
        }

        byte[] result = new byte[EnvelopeBytes + body.Length];
        Magic.CopyTo(result.AsSpan(0, 4));
        BinaryPrimitives.WriteUInt16LittleEndian(result.AsSpan(4, 2), FormatVersion);
        BinaryPrimitives.WriteUInt16LittleEndian(result.AsSpan(6, 2), flags);
        BinaryPrimitives.WriteUInt32LittleEndian(result.AsSpan(8, 4), (uint)payloadSize);
        body.CopyTo(result, EnvelopeBytes);
        return result;
    }

    public static RailNetworkData Decode(ReadOnlySpan<byte> source)
    {
        if (source.Length < EnvelopeBytes)
        {
            throw new InvalidDataException("Truncated ISRN envelope.");
        }

        if (!source[..4].SequenceEqual(Magic))
        {
            throw new InvalidDataException("Invalid ISRN magic header.");
        }

        ushort version = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(4, 2));
        if (version != FormatVersion)
        {
            throw new InvalidDataException($"Unsupported ISRN version {version}.");
        }

        ushort flags = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(6, 2));
        uint expectedLen = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(8, 4));
        if (expectedLen < HeaderBytes)
        {
            throw new InvalidDataException("ISRN uncompressed payload length smaller than header.");
        }

        byte[] payload;
        ReadOnlySpan<byte> body = source[EnvelopeBytes..];
        if ((flags & FlagZlibCompressed) != 0)
        {
            payload = new byte[expectedLen];
            using var ms = new MemoryStream(body.ToArray(), writable: false);
            using var zlib = new ZLibStream(ms, CompressionMode.Decompress);
            int totalRead = 0;
            while (totalRead < payload.Length)
            {
                int read = zlib.Read(payload, totalRead, payload.Length - totalRead);
                if (read == 0)
                {
                    break;
                }

                totalRead += read;
            }

            if (totalRead != payload.Length)
            {
                throw new InvalidDataException($"ISRN length mismatch: expected {payload.Length}, got {totalRead}.");
            }
        }
        else
        {
            if (body.Length != expectedLen)
            {
                throw new InvalidDataException($"ISRN raw length mismatch: expected {expectedLen}, got {body.Length}.");
            }

            payload = body.ToArray();
        }

        ReadOnlySpan<byte> p = payload;
        int pos = 0;
        uint nodeCount = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
        uint edgeCount = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
        uint vertexCount = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
        uint yardCount = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
        uint csrOffsetCount = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
        uint csrRefCount = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
        ulong fingerprint = BinaryPrimitives.ReadUInt64LittleEndian(p.Slice(pos, 8)); pos += 8;

        if (csrOffsetCount != nodeCount + 1)
        {
            throw new InvalidDataException("ISRN CSR offset count mismatch.");
        }

        long minRequired = HeaderBytes
            + (long)nodeCount * NodeBytes
            + (long)edgeCount * EdgeBytes
            + (long)vertexCount * VertexBytes
            + (long)yardCount * YardHeaderBytes
            + (long)csrOffsetCount * sizeof(uint)
            + (long)csrRefCount * CsrRefBytes;
        if (minRequired > p.Length)
        {
            throw new InvalidDataException($"ISRN payload truncated: need at least {minRequired} bytes, got {p.Length}.");
        }

        var nodes = new RailNode[nodeCount];
        for (int i = 0; i < nodes.Length; i++)
        {
            EnsureRemaining(p.Length, pos, NodeBytes, "node record");
            ulong nodeId = BinaryPrimitives.ReadUInt64LittleEndian(p.Slice(pos, 8)); pos += 8;
            double east = BinaryPrimitives.ReadDoubleLittleEndian(p.Slice(pos, 8)); pos += 8;
            double north = BinaryPrimitives.ReadDoubleLittleEndian(p.Slice(pos, 8)); pos += 8;
            var kind = (RailNodeKind)p[pos++];
            byte trackCount = p[pos++];
            ushort gauge = BinaryPrimitives.ReadUInt16LittleEndian(p.Slice(pos, 2)); pos += 2;
            int activeFrom = BinaryPrimitives.ReadInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            int activeTo = BinaryPrimitives.ReadInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            nodes[i] = new RailNode(nodeId, east, north, kind, trackCount, gauge, activeFrom, activeTo);
        }

        var edges = new RailEdge[edgeCount];
        for (int i = 0; i < edges.Length; i++)
        {
            EnsureRemaining(p.Length, pos, EdgeBytes, "edge record");
            ulong edgeId = BinaryPrimitives.ReadUInt64LittleEndian(p.Slice(pos, 8)); pos += 8;
            uint startIdx = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            uint endIdx = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            uint firstV = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            ushort vCount = BinaryPrimitives.ReadUInt16LittleEndian(p.Slice(pos, 2)); pos += 2;
            var trackClass = (RailTrackClass)p[pos++];
            var edgeFlags = (RailEdgeFlags)p[pos++];
            ushort gauge = BinaryPrimitives.ReadUInt16LittleEndian(p.Slice(pos, 2)); pos += 2;
            ushort maxGradeBp = BinaryPrimitives.ReadUInt16LittleEndian(p.Slice(pos, 2)); pos += 2;
            double lengthM = BinaryPrimitives.ReadDoubleLittleEndian(p.Slice(pos, 8)); pos += 8;
            double minCurveR = BinaryPrimitives.ReadDoubleLittleEndian(p.Slice(pos, 8)); pos += 8;
            ulong bridgeId = BinaryPrimitives.ReadUInt64LittleEndian(p.Slice(pos, 8)); pos += 8;
            int activeFrom = BinaryPrimitives.ReadInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            int activeTo = BinaryPrimitives.ReadInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            if (startIdx >= nodeCount || endIdx >= nodeCount)
            {
                throw new InvalidDataException($"Edge {edgeId} references invalid node index.");
            }

            edges[i] = new RailEdge(
                edgeId, startIdx, endIdx, firstV, vCount, trackClass, edgeFlags,
                gauge, maxGradeBp, lengthM, minCurveR, bridgeId, activeFrom, activeTo);
        }

        int vertexStart = pos;
        long vertexBytes = (long)vertexCount * VertexBytes;
        EnsureRemaining(p.Length, vertexStart, vertexBytes, "vertex array");
        var vertEast = new double[vertexCount];
        var vertNorth = new double[vertexCount];
        for (int i = 0; i < edges.Length; i++)
        {
            ref readonly RailEdge e = ref edges[i];
            if ((ulong)e.FirstVertexIndex + e.VertexCount > vertexCount)
            {
                throw new InvalidDataException($"Edge {e.EdgeId} vertex range out of bounds.");
            }

            ref readonly RailNode sn = ref nodes[e.StartNodeIndex];
            for (int k = 0; k < e.VertexCount; k++)
            {
                int vi = (int)e.FirstVertexIndex + k;
                int vPos = vertexStart + vi * VertexBytes;
                int deMm = BinaryPrimitives.ReadInt32LittleEndian(p.Slice(vPos, 4));
                int dnMm = BinaryPrimitives.ReadInt32LittleEndian(p.Slice(vPos + 4, 4));
                vertEast[vi] = sn.EastM + deMm * 0.001;
                vertNorth[vi] = sn.NorthM + dnMm * 0.001;
            }
        }

        pos = vertexStart + (int)vertexBytes;
        var yards = new RailYardRecord[yardCount];
        for (int i = 0; i < yards.Length; i++)
        {
            EnsureRemaining(p.Length, pos, YardHeaderBytes, "yard header");
            ulong yardId = BinaryPrimitives.ReadUInt64LittleEndian(p.Slice(pos, 8)); pos += 8;
            uint anchor = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            double east = BinaryPrimitives.ReadDoubleLittleEndian(p.Slice(pos, 8)); pos += 8;
            double north = BinaryPrimitives.ReadDoubleLittleEndian(p.Slice(pos, 8)); pos += 8;
            ushort sidings = BinaryPrimitives.ReadUInt16LittleEndian(p.Slice(pos, 2)); pos += 2;
            ushort capacity = BinaryPrimitives.ReadUInt16LittleEndian(p.Slice(pos, 2)); pos += 2;
            var kind = (RailYardKind)p[pos++];
            byte nameLen = p[pos++];
            pos += 2; // reserved
            EnsureRemaining(p.Length, pos, nameLen, "yard name");
            string name = nameLen > 0 ? Encoding.UTF8.GetString(p.Slice(pos, nameLen)) : string.Empty;
            pos += nameLen;
            yards[i] = new RailYardRecord(yardId, anchor, east, north, sidings, capacity, kind, name);
        }

        EnsureRemaining(p.Length, pos, (long)csrOffsetCount * sizeof(uint), "CSR offsets");
        var csrOffsets = new uint[csrOffsetCount];
        for (int i = 0; i < csrOffsets.Length; i++)
        {
            csrOffsets[i] = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
        }

        EnsureRemaining(p.Length, pos, (long)csrRefCount * CsrRefBytes, "CSR edge refs");
        var csrRefs = new RailCsrEdgeRef[csrRefCount];
        for (int i = 0; i < csrRefs.Length; i++)
        {
            uint ei = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            uint ni = BinaryPrimitives.ReadUInt32LittleEndian(p.Slice(pos, 4)); pos += 4;
            if (ei >= edgeCount || ni >= nodeCount)
            {
                throw new InvalidDataException($"CSR ref ({ei}, {ni}) out of bounds.");
            }

            csrRefs[i] = new RailCsrEdgeRef(ei, ni);
        }

        return new RailNetworkData
        {
            Nodes = nodes,
            Edges = edges,
            VertexEastM = vertEast,
            VertexNorthM = vertNorth,
            Yards = yards,
            CsrOffsets = csrOffsets,
            CsrEdgeRefs = csrRefs,
            SourcePinFingerprint = fingerprint,
        };
    }

    private static void EnsureRemaining(int totalLength, int offset, long bytesNeeded, string section)
    {
        if (bytesNeeded < 0 || offset < 0 || offset > totalLength || totalLength - offset < bytesNeeded)
        {
            throw new InvalidDataException(
                $"ISRN truncated while reading {section} (offset={offset}, need={bytesNeeded}, len={totalLength}).");
        }
    }

    private static long RoundNearest(double value) =>
        value >= 0.0 ? (long)(value + 0.5) : (long)(value - 0.5);
}
