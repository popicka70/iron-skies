using System;
using System.Buffers.Binary;
using System.IO;
using System.IO.Compression;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Traffic;

public enum RoadClass : byte
{
    Primary = 0,
    Secondary = 1,
    Tertiary = 2,
}

[Flags]
public enum RoadEdgeFlags : byte
{
    None = 0,
    Bridge = 1 << 0,
    OneWay = 1 << 1,
    Tunnel = 1 << 2,
    Disused = 1 << 3,
}

public readonly record struct RoadNode(ulong NodeId, double EastMeters, double NorthMeters, byte Kind);

public readonly record struct RoadEdge(
    ulong EdgeId,
    uint StartNode,
    uint EndNode,
    uint LengthMm,
    uint VertexStart,
    ushort VertexCount,
    ushort WidthCm,
    RoadClass RoadClass,
    RoadEdgeFlags Flags,
    ulong BridgeStructureId)
{
    public double LengthMeters => LengthMm * 0.001;
}

public readonly record struct RoadVertex(double EastMeters, double NorthMeters);

/// <summary>
/// Engine-free <c>ISRD</c> v1 continental major-road corridor graph (ADR-0036 / Spec 0068).
/// Stores CSR adjacency arrays and canonical <c>BridgeStructureId</c> links so collapsed
/// bridges sever road convoys cleanly with zero per-query heap allocations.
/// </summary>
public sealed class RoadNetworkGraph
{
    public const uint Magic = 0x44525349u; // "ISRD" little-endian
    public const ushort FormatVersion = 1;
    public const ushort FlagZlibCompressed = 1;
    public const int HeaderSize = 32;
    public const int NodeRecordSize = 24;
    public const int EdgeRecordSize = 40;
    public const int VertexRecordSize = 16;

    private readonly RoadNode[] _nodes;
    private readonly RoadEdge[] _edges;
    private readonly RoadVertex[] _vertices;
    private readonly uint[] _csrOffsets;
    private readonly uint[] _csrEdgeIndices;
    private readonly bool[] _edgeBlocked;

    public RoadNetworkGraph(
        RoadNode[] nodes,
        RoadEdge[] edges,
        RoadVertex[] vertices)
    {
        _nodes = nodes ?? throw new ArgumentNullException(nameof(nodes));
        _edges = edges ?? throw new ArgumentNullException(nameof(edges));
        _vertices = vertices ?? throw new ArgumentNullException(nameof(vertices));
        _edgeBlocked = new bool[_edges.Length];

        // Validate indices and build CSR outgoing adjacency table deterministically.
        var counts = new uint[_nodes.Length];
        for (int i = 0; i < _edges.Length; i++)
        {
            RoadEdge e = _edges[i];
            if (e.StartNode >= (uint)_nodes.Length || e.EndNode >= (uint)_nodes.Length)
            {
                throw new InvalidDataException($"Road edge {i} references out-of-range node.");
            }

            if ((uint)e.VertexStart + e.VertexCount > (uint)_vertices.Length || e.VertexCount < 2)
            {
                throw new InvalidDataException($"Road edge {i} has invalid vertex span.");
            }

            counts[e.StartNode]++;
        }

        _csrOffsets = new uint[_nodes.Length + 1];
        for (int n = 0; n < _nodes.Length; n++)
        {
            _csrOffsets[n + 1] = _csrOffsets[n] + counts[n];
        }

        _csrEdgeIndices = new uint[_edges.Length];
        var cursor = new uint[_nodes.Length];
        Array.Copy(_csrOffsets, cursor, _nodes.Length);
        for (int i = 0; i < _edges.Length; i++)
        {
            uint start = _edges[i].StartNode;
            _csrEdgeIndices[cursor[start]++] = (uint)i;
        }
    }

    public int NodeCount => _nodes.Length;
    public int EdgeCount => _edges.Length;
    public int VertexCount => _vertices.Length;

    public ref readonly RoadNode GetNode(int index) => ref _nodes[index];
    public ref readonly RoadEdge GetEdge(int index) => ref _edges[index];
    public ref readonly RoadVertex GetVertex(int index) => ref _vertices[index];

    public int OutgoingEdgeCount(int nodeIndex) =>
        (int)(_csrOffsets[nodeIndex + 1] - _csrOffsets[nodeIndex]);

    public int OutgoingEdgeAt(int nodeIndex, int localOffset) =>
        (int)_csrEdgeIndices[_csrOffsets[nodeIndex] + (uint)localOffset];

    public bool IsEdgePassable(int edgeIndex) =>
        (uint)edgeIndex < (uint)_edges.Length && !_edgeBlocked[edgeIndex];

    public void SetEdgeBlocked(int edgeIndex, bool blocked)
    {
        if ((uint)edgeIndex < (uint)_edges.Length)
        {
            _edgeBlocked[edgeIndex] = blocked;
        }
    }

    /// <summary>
    /// Marks every road edge carrying <paramref name="bridgeStructureId"/> as blocked/passable.
    /// Returns the number of matching edges updated.
    /// </summary>
    public int SetBridgeCollapsed(ulong bridgeStructureId, bool collapsed)
    {
        if (bridgeStructureId == 0UL)
        {
            return 0;
        }

        int updated = 0;
        for (int i = 0; i < _edges.Length; i++)
        {
            if (_edges[i].BridgeStructureId == bridgeStructureId)
            {
                _edgeBlocked[i] = collapsed;
                updated++;
            }
        }

        return updated;
    }

    /// <summary>
    /// Samples position and heading along an edge polyline at <paramref name="progressMeters"/>.
    /// Pure <c>double</c> + <see cref="DeterministicMath"/>; zero heap allocations.
    /// </summary>
    public void SampleEdge(
        int edgeIndex,
        double progressMeters,
        out double eastMeters,
        out double northMeters,
        out double headingRad)
    {
        RoadEdge edge = _edges[edgeIndex];
        double remaining = DeterministicMath.Clamp(progressMeters, 0.0, edge.LengthMeters);
        int start = (int)edge.VertexStart;
        int end = start + edge.VertexCount - 1;

        for (int v = start; v < end; v++)
        {
            RoadVertex a = _vertices[v];
            RoadVertex b = _vertices[v + 1];
            double dx = b.EastMeters - a.EastMeters;
            double dy = b.NorthMeters - a.NorthMeters;
            double segLen = DeterministicMath.Sqrt(dx * dx + dy * dy);
            if (segLen <= 1e-6)
            {
                continue;
            }

            if (remaining <= segLen || v == end - 1)
            {
                double t = DeterministicMath.Clamp(remaining / segLen, 0.0, 1.0);
                eastMeters = a.EastMeters + dx * t;
                northMeters = a.NorthMeters + dy * t;
                headingRad = DeterministicMath.Atan2(dx, dy);
                return;
            }

            remaining -= segLen;
        }

        RoadVertex last = _vertices[end];
        eastMeters = last.EastMeters;
        northMeters = last.NorthMeters;
        headingRad = 0.0;
    }

    public byte[] ToBinary(bool compress = true)
    {
        uint bridgeLinks = 0;
        for (int i = 0; i < _edges.Length; i++)
        {
            if (_edges[i].BridgeStructureId != 0UL)
            {
                bridgeLinks++;
            }
        }

        int payloadSize =
            _nodes.Length * (NodeRecordSize + 1)
            + (_nodes.Length + 1) * 4
            + _edges.Length * EdgeRecordSize
            + _vertices.Length * VertexRecordSize;
        var payload = new byte[payloadSize];
        Span<byte> span = payload;
        int pos = 0;

        for (int i = 0; i < _nodes.Length; i++)
        {
            BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(pos, 8), _nodes[i].NodeId);
            BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(pos + 8, 8), _nodes[i].EastMeters);
            BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(pos + 16, 8), _nodes[i].NorthMeters);
            pos += NodeRecordSize;
        }

        for (int i = 0; i < _nodes.Length; i++)
        {
            span[pos++] = _nodes[i].Kind;
        }

        for (int i = 0; i < _csrOffsets.Length; i++)
        {
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(pos, 4), _csrOffsets[i]);
            pos += 4;
        }

        for (int i = 0; i < _edges.Length; i++)
        {
            RoadEdge e = _edges[i];
            BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(pos, 8), e.EdgeId);
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(pos + 8, 4), e.StartNode);
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(pos + 12, 4), e.EndNode);
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(pos + 16, 4), e.LengthMm);
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(pos + 20, 4), e.VertexStart);
            BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(pos + 24, 2), e.VertexCount);
            BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(pos + 26, 2), e.WidthCm);
            span[pos + 28] = (byte)e.RoadClass;
            span[pos + 29] = (byte)e.Flags;
            BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(pos + 30, 2), 0);
            BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(pos + 32, 8), e.BridgeStructureId);
            pos += EdgeRecordSize;
        }

        for (int i = 0; i < _vertices.Length; i++)
        {
            BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(pos, 8), _vertices[i].EastMeters);
            BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(pos + 8, 8), _vertices[i].NorthMeters);
            pos += VertexRecordSize;
        }

        uint crc = ComputeCrc32(payload);
        byte[] body;
        ushort flags = 0;
        if (compress)
        {
            using var ms = new MemoryStream();
            using (var z = new ZLibStream(ms, CompressionLevel.Optimal, leaveOpen: true))
            {
                z.Write(payload, 0, payload.Length);
            }

            body = ms.ToArray();
            flags = FlagZlibCompressed;
        }
        else
        {
            body = payload;
        }

        var output = new byte[HeaderSize + body.Length];
        Span<byte> h = output;
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(0, 4), Magic);
        BinaryPrimitives.WriteUInt16LittleEndian(h.Slice(4, 2), FormatVersion);
        BinaryPrimitives.WriteUInt16LittleEndian(h.Slice(6, 2), flags);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(8, 4), (uint)_nodes.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(12, 4), (uint)_edges.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(16, 4), (uint)_vertices.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(20, 4), bridgeLinks);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(24, 4), 0u);
        BinaryPrimitives.WriteUInt32LittleEndian(h.Slice(28, 4), crc);
        Buffer.BlockCopy(body, 0, output, HeaderSize, body.Length);
        return output;
    }

    public static RoadNetworkGraph FromBinary(ReadOnlySpan<byte> data)
    {
        if (data.Length < HeaderSize)
        {
            throw new InvalidDataException("ISRD buffer smaller than 32-byte header.");
        }

        uint magic = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(0, 4));
        if (magic != Magic)
        {
            throw new InvalidDataException($"Invalid ISRD magic 0x{magic:X8}.");
        }

        ushort version = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(4, 2));
        if (version != FormatVersion)
        {
            throw new InvalidDataException($"Unsupported ISRD version {version}.");
        }

        ushort flags = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(6, 2));
        int nodeCount = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(8, 4)));
        int edgeCount = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(12, 4)));
        int vertexCount = checked((int)BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(16, 4)));
        uint expectedCrc = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(28, 4));

        int expectedPayloadSize = checked(
            nodeCount * (NodeRecordSize + 1)
            + (nodeCount + 1) * 4
            + edgeCount * EdgeRecordSize
            + vertexCount * VertexRecordSize);

        ReadOnlySpan<byte> payload;
        if ((flags & FlagZlibCompressed) != 0)
        {
            using var input = new MemoryStream(data.Slice(HeaderSize).ToArray());
            using var z = new ZLibStream(input, CompressionMode.Decompress);
            // Straight into one buffer of the final size: a theatre has dozens of these files.
            var unpacked = new byte[expectedPayloadSize];
            int read = z.ReadAtLeast(unpacked, unpacked.Length, throwOnEndOfStream: false);
            if (read == unpacked.Length && z.ReadByte() >= 0)
            {
                throw new InvalidDataException(
                    $"ISRD payload length mismatch: expected {expectedPayloadSize}, got more.");
            }

            payload = unpacked.AsSpan(0, read);
        }
        else
        {
            payload = data.Slice(HeaderSize);
        }

        if (payload.Length != expectedPayloadSize)
        {
            throw new InvalidDataException(
                $"ISRD payload length mismatch: expected {expectedPayloadSize}, got {payload.Length}.");
        }

        uint actualCrc = ComputeCrc32(payload);
        if (actualCrc != expectedCrc)
        {
            throw new InvalidDataException(
                $"ISRD CRC32 mismatch: expected 0x{expectedCrc:X8}, got 0x{actualCrc:X8}.");
        }

        ReadOnlySpan<byte> span = payload;
        int pos = 0;
        var nodes = new RoadNode[nodeCount];
        for (int i = 0; i < nodeCount; i++)
        {
            ulong id = BinaryPrimitives.ReadUInt64LittleEndian(span.Slice(pos, 8));
            double east = BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(pos + 8, 8));
            double north = BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(pos + 16, 8));
            nodes[i] = new RoadNode(id, east, north, 0);
            pos += NodeRecordSize;
        }

        for (int i = 0; i < nodeCount; i++)
        {
            RoadNode n = nodes[i];
            nodes[i] = n with { Kind = span[pos++] };
        }

        // Skip stored CSR offsets (rebuilt & validated deterministically in constructor).
        pos += (nodeCount + 1) * 4;

        var edges = new RoadEdge[edgeCount];
        for (int i = 0; i < edgeCount; i++)
        {
            ulong edgeId = BinaryPrimitives.ReadUInt64LittleEndian(span.Slice(pos, 8));
            uint startNode = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(pos + 8, 4));
            uint endNode = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(pos + 12, 4));
            uint lengthMm = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(pos + 16, 4));
            uint vertexStart = BinaryPrimitives.ReadUInt32LittleEndian(span.Slice(pos + 20, 4));
            ushort vertexCountForEdge = BinaryPrimitives.ReadUInt16LittleEndian(span.Slice(pos + 24, 2));
            ushort widthCm = BinaryPrimitives.ReadUInt16LittleEndian(span.Slice(pos + 26, 2));
            var roadClass = (RoadClass)span[pos + 28];
            var edgeFlags = (RoadEdgeFlags)span[pos + 29];
            ulong bridgeId = BinaryPrimitives.ReadUInt64LittleEndian(span.Slice(pos + 32, 8));
            edges[i] = new RoadEdge(
                edgeId, startNode, endNode, lengthMm, vertexStart, vertexCountForEdge, widthCm, roadClass, edgeFlags, bridgeId);
            pos += EdgeRecordSize;
        }

        var vertices = new RoadVertex[vertexCount];
        for (int i = 0; i < vertexCount; i++)
        {
            double east = BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(pos, 8));
            double north = BinaryPrimitives.ReadDoubleLittleEndian(span.Slice(pos + 8, 8));
            vertices[i] = new RoadVertex(east, north);
            pos += VertexRecordSize;
        }

        return new RoadNetworkGraph(nodes, edges, vertices);
    }

    public static RoadNetworkGraph LoadFromFile(string path) => FromBinary(File.ReadAllBytes(path));

    internal static uint ComputeCrc32(ReadOnlySpan<byte> data)
    {
        uint crc = 0xFFFFFFFFu;
        for (int i = 0; i < data.Length; i++)
        {
            crc ^= data[i];
            for (int bit = 0; bit < 8; bit++)
            {
                uint mask = (uint)-(int)(crc & 1u);
                crc = (crc >> 1) ^ (0xEDB88320u & mask);
            }
        }

        return ~crc;
    }
}
