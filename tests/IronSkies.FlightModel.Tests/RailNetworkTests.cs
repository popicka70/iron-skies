using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class RailNetworkTests
{
    private sealed class FakeSegmentedDamage : ISegmentedDamageReader
    {
        private readonly ulong _collapsedId;

        public FakeSegmentedDamage(ulong collapsedId) => _collapsedId = collapsedId;

        public uint SegmentedRevision => 1;

        public bool TryGetSegmentedState(ulong canonicalId, out SegmentedStructureSnapshot snapshot)
        {
            if (canonicalId == _collapsedId)
            {
                snapshot = new SegmentedStructureSnapshot(
                    canonicalId, SegmentedKind.Bridge, 2, 0b00_10, 0, 0, 1, 0f, 0f, 0f);
                return true;
            }

            snapshot = default;
            return false;
        }

        public SectionStage GetSectionStage(ulong canonicalId, int sectionIndex) =>
            canonicalId == _collapsedId && sectionIndex == 0 ? SectionStage.Collapsed : SectionStage.Intact;

        public bool IsPierCollapsed(ulong canonicalId, int pierIndex) => false;

        public bool IsDamBreached(ulong canonicalId, out double breachFraction, out double floodAgeSeconds, out double reservoirDrawdownMeters)
        {
            breachFraction = 0.0;
            floodAgeSeconds = 0.0;
            reservoirDrawdownMeters = 0.0;
            return false;
        }

        public void CopyActiveDamFloods(Span<ActiveDamFlood> destination, out int count) => count = 0;
    }

    private sealed class SteppedGround : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) => eastMeters >= 500.0 ? 20.0 : 10.0;
    }

    private static RailNetworkData BuildFixtureData()
    {
        var nodes = new[]
        {
            new RailNode(1001, 0.0, 0.0, RailNodeKind.Station, 2, 1435),
            new RailNode(1002, 1000.0, 0.0, RailNodeKind.TunnelPortal, 2, 1435),
            new RailNode(1003, 2000.0, 0.0, RailNodeKind.TunnelPortal, 2, 1435),
            new RailNode(1004, 3000.0, 0.0, RailNodeKind.BridgeAbutment, 2, 1435),
            new RailNode(1005, 4000.0, 0.0, RailNodeKind.Station, 2, 1435),
            // Alternate southern bypass (avoids bridge on edge 3).
            new RailNode(1006, 2000.0, -500.0, RailNodeKind.Switch, 1, 1435),
            // Isolated broad-gauge node (1520 mm).
            new RailNode(2001, 4000.0, 0.0, RailNodeKind.Endpoint, 1, 1520),
            new RailNode(2002, 5000.0, 0.0, RailNodeKind.Endpoint, 1, 1520),
        };

        var bridgeLine = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Rail,
            Bridge = StructureCell.Bridge.Truss,
            Flags = StructureCell.LineBridge,
            Width = 3.8f,
            Points = new[] { 3000f, 0f, 3500f, 10f, 4000f, 0f },
        };
        ulong bridgeId = BridgeGeometry.ComputeCellBridgeId(0, 0, bridgeLine);

        var edges = new[]
        {
            new RailEdge(10, 0, 1, 0, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 50, 1000.0, 50000.0),
            new RailEdge(11, 1, 2, 2, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.Tunnel | RailEdgeFlags.DoubleTrack, 1435, 0, 1000.0, 50000.0),
            new RailEdge(12, 2, 3, 4, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 40, 1000.0, 50000.0),
            new RailEdge(13, 3, 4, 6, 3, RailTrackClass.MainlineSingle, RailEdgeFlags.Bridge, 1435, 0, 1000.2, 2500.0, bridgeId),
            new RailEdge(14, 2, 5, 9, 2, RailTrackClass.Branch, RailEdgeFlags.None, 1435, 80, 500.0, 400.0),
            new RailEdge(15, 5, 4, 11, 2, RailTrackClass.Branch, RailEdgeFlags.None, 1435, 80, 2061.5528128, 800.0),
            new RailEdge(16, 6, 7, 13, 2, RailTrackClass.MainlineSingle, RailEdgeFlags.None, 1520, 0, 1000.0, 50000.0),
        };

        var vertE = new[]
        {
            0.0, 1000.0,
            1000.0, 2000.0,
            2000.0, 3000.0,
            3000.0, 3500.0, 4000.0,
            2000.0, 2000.0,
            2000.0, 4000.0,
            4000.0, 5000.0,
        };
        var vertN = new[]
        {
            0.0, 0.0,
            0.0, 0.0,
            0.0, 0.0,
            0.0, 10.0, 0.0,
            0.0, -500.0,
            -500.0, 0.0,
            0.0, 0.0,
        };

        var yards = new[]
        {
            new RailYardRecord(501, 0, 0.0, 0.0, 6, 80, RailYardKind.MarshallingYard, "Caen Triage"),
        };

        var csrOffsets = new uint[] { 0, 1, 3, 6, 8, 10, 12, 13, 14 };
        var csrRefs = new[]
        {
            new RailCsrEdgeRef(0, 1),
            new RailCsrEdgeRef(0, 0), new RailCsrEdgeRef(1, 2),
            new RailCsrEdgeRef(1, 1), new RailCsrEdgeRef(2, 3), new RailCsrEdgeRef(4, 5),
            new RailCsrEdgeRef(2, 2), new RailCsrEdgeRef(3, 4),
            new RailCsrEdgeRef(3, 3), new RailCsrEdgeRef(5, 5),
            new RailCsrEdgeRef(4, 2), new RailCsrEdgeRef(5, 4),
            new RailCsrEdgeRef(6, 7),
            new RailCsrEdgeRef(6, 6),
        };

        return new RailNetworkData
        {
            Nodes = nodes,
            Edges = edges,
            VertexEastM = vertE,
            VertexNorthM = vertN,
            Yards = yards,
            CsrOffsets = csrOffsets,
            CsrEdgeRefs = csrRefs,
            SourcePinFingerprint = 0xCAFEBABE12345678UL,
        };
    }

    [Fact]
    public void IsrnV1Codec_RoundTripsCompressedAndUncompressed()
    {
        RailNetworkData original = BuildFixtureData();
        foreach (bool compress in new[] { false, true })
        {
            byte[] encoded = RailNetworkCodec.Encode(original, compress);
            Assert.Equal((byte)'I', encoded[0]);
            Assert.Equal((byte)'S', encoded[1]);
            Assert.Equal((byte)'R', encoded[2]);
            Assert.Equal((byte)'N', encoded[3]);

            RailNetworkData decoded = RailNetworkCodec.Decode(encoded);
            Assert.Equal(original.SourcePinFingerprint, decoded.SourcePinFingerprint);
            Assert.Equal(original.Nodes.Length, decoded.Nodes.Length);
            Assert.Equal(original.Edges.Length, decoded.Edges.Length);
            Assert.Single(decoded.Yards);
            Assert.Equal("Caen Triage", decoded.Yards[0].Name);
            Assert.Equal(original.Edges[3].BridgeStructureId, decoded.Edges[3].BridgeStructureId);
            Assert.Equal(0xBD0EEE42ED54793BUL, decoded.Edges[3].BridgeStructureId); // matches Python build_rail_network.py
            Assert.True(decoded.Edges[1].IsTunnel);
            Assert.Equal(1520, decoded.Edges[6].GaugeMm);
            for (int i = 0; i < original.VertexEastM.Length; i++)
            {
                Assert.Equal(original.VertexEastM[i], decoded.VertexEastM[i], precision: 3);
                Assert.Equal(original.VertexNorthM[i], decoded.VertexNorthM[i], precision: 3);
            }
        }
    }

    [Fact]
    public void RoutePlanner_RespectsTunnelBridgeCollapseGaugeBreakAndZeroAlloc()
    {
        var graph = new RailNetworkGraph(BuildFixtureData());
        var state = new RailNetworkState();
        var planner = new RailRoutePlanner(graph);
        Span<int> route = stackalloc int[16];

        // Intact mainline takes edges 0 -> 1 (tunnel) -> 2 -> 3 (bridge).
        Assert.True(planner.TryFindRoute(0, 4, 1435, state, null, null, false, route, out int count, out double len));
        Assert.Equal(4, count);
        Assert.Equal(1, route[1]);
        Assert.Equal(3, route[3]);
        Assert.InRange(len, 4000.0, 4001.0);

        // Collapsing ADR-0023 bridge forces automatic reroute onto southern bypass (0 -> 1 -> 4 -> 5).
        var collapsed = new FakeSegmentedDamage(graph.GetEdge(3).BridgeStructureId);
        Assert.True(planner.TryFindRoute(0, 4, 1435, state, collapsed, null, false, route, out int bypassCount, out double bypassLen));
        Assert.Equal(4, bypassCount);
        Assert.Equal(4, route[2]);
        Assert.Equal(5, route[3]);
        Assert.True(bypassLen > len);

        // Gauge break: cannot route from 1435 node 0 to 1520 node 7.
        Assert.False(planner.TryFindRoute(0, 7, 1435, state, null, null, false, route, out _, out _));

        // Zero-allocation verification after warmup.
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 100; i++)
        {
            Assert.True(planner.TryFindRoute(0, 4, 1435, state, collapsed, null, false, route, out _, out _));
        }

        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0, after - before);
    }

    [Fact]
    public void RailNetworkState_BlastCutsAndGradeSmoothingWork()
    {
        var graph = new RailNetworkGraph(BuildFixtureData());
        var state = new RailNetworkState();
        // Blast 5 m north of edge 0 with 5 m crater radius (threshold = 6.0 m).
        int added = state.ApplyBlast(graph, 500.0, 5.0, 5.0, cutTick: 120);
        Assert.Equal(1, added);
        Assert.False(state.IsEdgePassable(graph, 0, null));
        Assert.True(state.IsSegmentCut(10, RailNetworkState.SegmentIndexForDistance(500.0)));
        Assert.True(state.TryGetNearestBlockageOnEdge(graph, 0, 100.0, true, null, out double ahead, out bool isBridge));
        Assert.False(isBridge);
        Assert.InRange(ahead, 399.0, 401.0);

        // A 10 m terrain step at x = 500 becomes a continuous ramp over one terrain triangle
        // (25 m), on the same level as the visible rails, never a jump.
        var stepped = new SteppedGround();
        var bed = new RailBed();
        double previous = graph.SampleSmoothedElevation(0, 460.0, stepped);
        Assert.InRange(previous, 9.99, 10.01);
        for (double d = 461.0; d <= 520.0; d += 1.0)
        {
            double height = graph.SampleSmoothedElevation(0, d, stepped);
            graph.SampleEdge(0, d, out RailEdgeSample s);
            Assert.InRange(height - previous, -1e-9, 0.45);
            Assert.InRange(height - bed.HeightAt(stepped, s.EastM, s.NorthM), -0.6, 0.6);
            previous = height;
        }

        Assert.InRange(previous, 19.99, 20.01);
    }

    [Fact]
    public void RailNetProtocol_RoundTripsWithinMtuAndZeroAlloc()
    {
        var entries = new RailCutWireEntry[RailNetProtocol.MaxEntriesPerPacket];
        for (int i = 0; i < entries.Length; i++)
        {
            entries[i] = new RailCutWireEntry((ulong)(100 + i), (uint)(i * 250_000), 650, (ushort)i, (uint)(1000 + i));
        }

        Span<byte> packet = stackalloc byte[RailNetProtocol.MaxPacketBytes];
        int bytes = RailNetProtocol.Encode(RailCutPacketKind.FullChunk, 42, 0, 1, entries, packet);
        Assert.InRange(bytes, RailNetProtocol.HeaderBytes, RailNetProtocol.MaxPacketBytes);
        Assert.Equal(RailNetProtocol.TypeRailCut, packet[0]);

        Span<RailCutWireEntry> decoded = stackalloc RailCutWireEntry[RailNetProtocol.MaxEntriesPerPacket];
        long before = GC.GetAllocatedBytesForCurrentThread();
        Assert.True(RailNetProtocol.TryDecode(packet[..bytes], decoded, out RailCutPacketHeader header));
        long after = GC.GetAllocatedBytesForCurrentThread();
        Assert.Equal(0, after - before);
        Assert.Equal(RailCutPacketKind.FullChunk, header.Kind);
        Assert.Equal(42u, header.Revision);
        Assert.Equal(entries.Length, header.EntryCount);
        Assert.Equal(entries[53], decoded[53]);

        Span<byte> ackBuf = stackalloc byte[RailNetProtocol.HeaderBytes];
        int ackLen = RailNetProtocol.EncodeAck(42, ackBuf);
        Assert.Equal(RailNetProtocol.HeaderBytes, ackLen);
        Assert.True(RailNetProtocol.TryDecode(ackBuf[..ackLen], decoded, out RailCutPacketHeader ackHeader));
        Assert.Equal(RailCutPacketKind.Ack, ackHeader.Kind);
        Assert.Equal(42u, ackHeader.Revision);
    }

    [Fact]
    public void RailNetworkCodec_RejectsTruncatedAndCorruptedPayloads()
    {
        byte[] encoded = RailNetworkCodec.Encode(BuildFixtureData(), compress: false);

        // Truncate right in the middle of the yard / CSR section.
        Assert.Throws<System.IO.InvalidDataException>(() => RailNetworkCodec.Decode(encoded.AsSpan(0, encoded.Length - 1)));

        // Corrupt expected uncompressed length smaller than header-declared table sizes.
        byte[] badHeader = (byte[])encoded.Clone();
        // Overwrite yard count at payload offset 12 (envelope 12 + 3*4).
        System.Buffers.Binary.BinaryPrimitives.WriteUInt32LittleEndian(badHeader.AsSpan(12 + 12, 4), 10_000u);
        Assert.Throws<System.IO.InvalidDataException>(() => RailNetworkCodec.Decode(badHeader));

        // Corrupt yard name length beyond remaining payload bytes.
        RailNetworkData withYard = BuildFixtureData();
        byte[] yardEncoded = RailNetworkCodec.Encode(withYard, compress: false);
        byte[] truncatedYard = (byte[])yardEncoded.Clone();
        // Trim last byte and keep envelope expectedLen matching body length so inner bounds check triggers.
        byte[] shorter = truncatedYard[..^1];
        System.Buffers.Binary.BinaryPrimitives.WriteUInt32LittleEndian(shorter.AsSpan(8, 4), (uint)(shorter.Length - 12));
        Assert.Throws<System.IO.InvalidDataException>(() => RailNetworkCodec.Decode(shorter));
    }

    [Fact]
    public void RailNetworkState_ApplyBlast_SpatialEdgeGridMatchesBruteForceAndZeroAlloc()
    {
        // Build a multi-cell grid with edges inside single cells, crossing 4 km cell borders,
        // and curving across 3 cells so both single-cell and multi-cell ApplyBlast paths execute.
        var nodes = new RailNode[]
        {
            new(1, 3900.0, 3900.0, RailNodeKind.Endpoint, 1, 1435),
            new(2, 4100.0, 4100.0, RailNodeKind.Endpoint, 1, 1435),
            new(3, 100.0, 100.0, RailNodeKind.Endpoint, 1, 1435),
            new(4, 8500.0, 4200.0, RailNodeKind.Endpoint, 1, 1435),
            new(5, 12000.0, 12000.0, RailNodeKind.Endpoint, 1, 1435),
            new(6, 12200.0, 12000.0, RailNodeKind.Endpoint, 1, 1435),
        };
        var vertexE = new double[]
        {
            3900.0, 4000.0, 4100.0,          // Edge 0: crosses (0,0)-(1,1) corner
            100.0, 4010.0, 8500.0,           // Edge 1: long multi-cell curved edge
            12000.0, 12100.0, 12200.0,       // Edge 2: isolated far cell (3,3)
        };
        var vertexN = new double[]
        {
            3900.0, 4000.0, 4100.0,
            100.0, 3995.0, 4200.0,
            12000.0, 12000.0, 12000.0,
        };
        var edges = new RailEdge[]
        {
            new(101, 0, 1, 0, 3, RailTrackClass.MainlineSingle, RailEdgeFlags.None, 1435, 0, 282.84, 50000.0),
            new(102, 2, 3, 3, 3, RailTrackClass.MainlineSingle, RailEdgeFlags.None, 1435, 0, 10_000.0, 50000.0),
            new(103, 4, 5, 6, 3, RailTrackClass.MainlineSingle, RailEdgeFlags.None, 1435, 0, 200.0, 50000.0),
        };
        var graph = new RailNetworkGraph(new RailNetworkData
        {
            SourcePinFingerprint = 0x1234UL,
            Nodes = nodes,
            Edges = edges,
            VertexEastM = vertexE,
            VertexNorthM = vertexN,
            Yards = Array.Empty<RailYardRecord>(),
            CsrOffsets = new uint[] { 0, 0, 0, 0, 0, 0, 0 },
            CsrEdgeRefs = Array.Empty<RailCsrEdgeRef>(),
        });

        var probes = new (double E, double N, double R)[]
        {
            (4000.0, 4000.0, 30.0),   // 4-cell corner: hits edges 0 & 1
            (12100.0, 12005.0, 10.0), // Single cell: hits edge 2
            (6000.0, 6000.0, 25.0),   // Empty miss
            (3950.0, 3950.0, 120.0),  // Multi-cell large blast
        };

        foreach ((double e, double n, double r) in probes)
        {
            var actual = new RailNetworkState();
            int actualAdded = actual.ApplyBlast(graph, e, n, r, 10u);

            var expected = new RailNetworkState();
            double threshold = RailNetworkState.CraterCutFactor * r;
            int expectedAdded = 0;
            for (int i = 0; i < graph.EdgeCount; i++)
            {
                double dist = graph.DistanceToEdgeMeters(i, e, n, out double along);
                if (dist <= threshold && expected.TryRecordCut(graph.GetEdge(i).EdgeId, along, r, 10u, out _))
                {
                    expectedAdded++;
                }
            }

            Assert.Equal(expectedAdded, actualAdded);
            Assert.Equal(expected.CutCount, actual.CutCount);
            for (int i = 0; i < graph.EdgeCount; i++)
            {
                ulong id = graph.GetEdge(i).EdgeId;
                Assert.Equal(expected.HasAnyCutOnEdge(id), actual.HasAnyCutOnEdge(id));
            }
        }

        var allocState = new RailNetworkState();
        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => allocState.Reset(),
            body: () =>
            {
                allocState.ApplyBlast(graph, 4000.0, 4000.0, 30.0, 1u);
                allocState.ApplyBlast(graph, 12100.0, 12005.0, 10.0, 2u);
                allocState.ApplyBlast(graph, 6000.0, 6000.0, 25.0, 3u);
            });
        Assert.Equal(0L, allocated);
    }
}
