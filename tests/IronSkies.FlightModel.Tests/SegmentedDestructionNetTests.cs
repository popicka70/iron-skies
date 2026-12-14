using System;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class SegmentedDestructionNetTests
{
    [Fact]
    public void TypeStructSegmented_RoundTripsMultipleChunksAndRejectsBadPackets()
    {
        var entries = new SegmentedStructureSnapshot[65];
        for (int i = 0; i < entries.Length; i++)
        {
            entries[i] = new SegmentedStructureSnapshot(
                BridgeGeometry.CellBridgeKeyBase | (ulong)(uint)(i + 1),
                i % 3 == 0 ? SegmentedKind.DamArch : SegmentedKind.Bridge,
                sectionCount: (byte)(2 + (i % 6)),
                stageBits: (ushort)(i & 0x0FFF),
                pierCollapsedMask: (ushort)(i & 0x1F),
                fireMask: (byte)(i & 0x07),
                revision: 42u,
                breachFraction: (i % 3 == 0) ? 0.35f : 0.0f,
                floodAgeSeconds: 12.5f + i,
                reservoirDrawdownMeters: 2.25f);
        }

        byte[][] chunks = DestructionNetProtocol.EncodeSegmentedChunks(42u, isFullSnapshot: true, entries);
        Assert.Equal(2, chunks.Length);
        Assert.All(chunks, c => Assert.True(c.Length <= DestructionNetProtocol.MaxPacketBytes));

        var reassembler = new SegmentedFullReassembler();
        // Feed in reverse order to test out-of-order reassembly.
        Assert.True(DestructionNetProtocol.TryDecodeSegmentedChunk(chunks[1], out NetStructureSegmentedChunk c1));
        Assert.False(reassembler.TryAddChunk(in c1, out _, out _, out _));

        Assert.True(DestructionNetProtocol.TryDecodeSegmentedChunk(chunks[0], out NetStructureSegmentedChunk c0));
        Assert.True(reassembler.TryAddChunk(in c0, out uint doneRev, out bool isFull, out SegmentedStructureSnapshot[] decoded));

        Assert.Equal(42u, doneRev);
        Assert.True(isFull);
        Assert.Equal(entries.Length, decoded.Length);
        for (int i = 0; i < entries.Length; i++)
        {
            Assert.Equal(entries[i].CanonicalId, decoded[i].CanonicalId);
            Assert.Equal(entries[i].StageBits, decoded[i].StageBits);
            Assert.Equal(entries[i].PierCollapsedMask, decoded[i].PierCollapsedMask);
            Assert.Equal(entries[i].BreachFraction, decoded[i].BreachFraction);
        }

        // Reject truncated packet.
        Assert.False(DestructionNetProtocol.TryDecodeSegmentedChunk(chunks[0].AsSpan(0, 5), out _));
    }

    [Fact]
    public void TypeStructAck_BackwardsCompatibleWithAndWithoutSegmentedRev()
    {
        NetStructureCellAck[] cells = [new NetStructureCellAck(1, -2, 7u)];
        NetStructureBlockAck[] blocks = [new NetStructureBlockAck(0, 0, 3u)];

        byte[] legacy = DestructionNetProtocol.EncodeAck(hasLandmarkRev: true, landmarkRev: 9u, cells, blocks);
        Assert.True(DestructionNetProtocol.TryDecodeAck(legacy, out NetStructureAck decodedLegacy));
        Assert.True(decodedLegacy.HasLandmarkRev);
        Assert.Equal(9u, decodedLegacy.LandmarkRev);
        Assert.False(decodedLegacy.HasSegmentedRev);
        Assert.Equal(0u, decodedLegacy.SegmentedRev);

        byte[] withSeg = DestructionNetProtocol.EncodeAck(
            hasLandmarkRev: true, landmarkRev: 9u,
            hasSegmentedRev: true, segmentedRev: 17u, cells, blocks);
        Assert.True(DestructionNetProtocol.TryDecodeAck(withSeg, out NetStructureAck decodedWithSeg));
        Assert.True(decodedWithSeg.HasLandmarkRev);
        Assert.Equal(9u, decodedWithSeg.LandmarkRev);
        Assert.True(decodedWithSeg.HasSegmentedRev);
        Assert.Equal(17u, decodedWithSeg.SegmentedRev);
    }

    [Fact]
    public void SchedulerAndClientSync_ReplicatesSegmentedDeltaAndLateJoinToBitIdenticalWireHash()
    {
        var config = DestructionConfig.CreateDefault();
        var serverState = new WorldDestructionState(config);
        var scheduler = new DestructionInterestScheduler();
        scheduler.AddPeer(peerId: 1);
        scheduler.UpdatePeerPose(1, 0.0, 0.0, 500.0, 0.0, 0.0);

        ulong bridgeId = BridgeGeometry.CellBridgeKeyBase | 0x4444UL;
        ulong damId = StructureIdentity.LandmarkKeyBase | 0x5555UL;
        serverState.ApplySegmentedSectionDamage(
            bridgeId, SegmentedKind.Bridge, 4, 1, 2500, 1800, 10, out _, out _);

        var client1State = new WorldDestructionState(config);
        var client1Sync = new DestructionClientSync(client1State);

        scheduler.Tick(nowSeconds: 1.0, dtSeconds: 0.25, serverState, (_, pkt) =>
        {
            Assert.True(client1Sync.HandlePacket(pkt));
        });

        Assert.Equal(serverState.SegmentedRevision, client1State.SegmentedRevision);
        Assert.Equal(serverState.WireStateHash(), client1State.WireStateHash());
        Assert.True(client1Sync.TryBuildAck(1.0, out byte[] ack1));
        Assert.True(DestructionNetProtocol.TryDecodeAck(ack1, out NetStructureAck parsedAck1));
        Assert.True(scheduler.OnPeerAck(1, 1.05, in parsedAck1, serverState));
        Assert.Equal(serverState.SegmentedRevision, scheduler.GetPeerAckedSegmentedRev(1));

        // Second mutation + dam breach (delta sync for peer 1, late-join full snapshot for peer 2).
        serverState.ApplySegmentedSectionDamage(
            damId, SegmentedKind.DamArch, 6, 3, 6000, 5000, 20, out _, out _);
        serverState.StepSegmentedAndFloods(dtSeconds: 10.0, currentTick: 2420);

        scheduler.AddPeer(peerId: 2);
        scheduler.UpdatePeerPose(2, 0.0, 0.0, 500.0, 0.0, 0.0);
        var client2State = new WorldDestructionState(config);
        var client2Sync = new DestructionClientSync(client2State);

        scheduler.Tick(nowSeconds: 2.0, dtSeconds: 0.5, serverState, (pid, pkt) =>
        {
            if (pid == 1) Assert.True(client1Sync.HandlePacket(pkt));
            else if (pid == 2) Assert.True(client2Sync.HandlePacket(pkt));
        });

        Assert.Equal(serverState.WireStateHash(), client1State.WireStateHash());
        Assert.Equal(serverState.WireStateHash(), client2State.WireStateHash());
        Assert.True(client2State.IsDamBreached(damId, out double breach2, out double age2, out _));
        Assert.True(breach2 > 0.1);
        Assert.True(age2 >= 9.9);
    }
}
