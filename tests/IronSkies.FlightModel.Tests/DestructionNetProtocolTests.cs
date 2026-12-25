using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public class DestructionNetProtocolTests
{
    [Fact]
    public void MessageTypeIds_FollowLegacyAllocationsWithoutOverlap()
    {
        // Legacy NetProtocol uses 1..14, GlobeNetProtocol uses 15..17.
        Assert.Equal(14, NetProtocol.TypeInputTrim);
        Assert.Equal(15, GlobeNetProtocol.TypeJoin);
        Assert.Equal(16, GlobeNetProtocol.TypeSnapshot);
        Assert.Equal(17, GlobeNetProtocol.TypeWelcome);

        Assert.Equal(18, DestructionNetProtocol.TypeStructCellDelta);
        Assert.Equal(19, DestructionNetProtocol.TypeStructCellFull);
        Assert.Equal(20, DestructionNetProtocol.TypeStructBlockSummary);
        Assert.Equal(21, DestructionNetProtocol.TypeStructLandmarks);
        Assert.Equal(22, DestructionNetProtocol.TypeStructAck);
        Assert.Equal(23, DestructionNetProtocol.TypeStructDetonation);
        Assert.Equal(24, DestructionNetProtocol.TypeStructCompat);

        // Legacy messages remain byte-identical and decodable.
        byte[] join = NetProtocol.EncodeJoinRequest(1);
        Assert.Equal(new byte[] { NetProtocol.TypeJoinRequest, 1 }, join);

        var frame = new NetControlFrame(12u, 34u, new Controls(Throttle: 0.75, Elevator: 0.1, Release: true));
        byte[] input = NetProtocol.EncodeInputTrim(frame);
        Assert.Equal(NetProtocol.TypeInputTrim, input[0]);
        Assert.Equal(67, input.Length);
        Assert.True(NetProtocol.TryDecodeInputTrim(input, out NetControlFrame decodedFrame));
        Assert.Equal(12u, decodedFrame.Sequence);
        Assert.True(decodedFrame.Controls.Release);

        byte[] globeJoin = GlobeNetProtocol.EncodeJoin(2);
        Assert.Equal(new byte[] { GlobeNetProtocol.TypeJoin, GlobeNetProtocol.Version, 2 }, globeJoin);
    }

    [Fact]
    public void CellDelta_RoundTripsMixedOsmTowersProceduralAndRazedMask()
    {
        var mask = default(RazedSectorMask);
        mask.Set(0, 0);
        mask.Set(7, 11);
        mask.Set(15, 15);

        ulong osm1 = StructureIdentity.CanonicalId((100_000UL << 3) | 2UL, 0); // stripped to << 3
        ulong tower1 = StructureIdentity.CanonicalId((100_000UL << 3) | 7UL, 0); // kept as | 7
        ulong osm2 = StructureIdentity.CanonicalId((100_042UL << 3) | 0UL, 0);
        ulong proc1 = StructureIdentity.ProceduralBit | 0x0012_3456_789A_BCDEUL;
        ulong proc2 = StructureIdentity.ProceduralBit | 0x7FFF_0000_1111_2222UL;

        // Pass unsorted + duplicate for osm1 (last entry must win).
        BuildingWireEntry[] input =
        {
            new(proc2, new BuildingDamageFlags(DamageStage.Rubble, FireState.BurnedOut, 3)),
            new(osm1, new BuildingDamageFlags(DamageStage.Light, FireState.None, 0)),
            new(osm2, new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 2)),
            new(tower1, new BuildingDamageFlags(DamageStage.Rubble, FireState.Smouldering, 1)),
            new(proc1, new BuildingDamageFlags(DamageStage.Light, FireState.None, 1)),
            new(osm1, new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 3)),
        };

        Assert.True(DestructionNetProtocol.TryEncodeCellDelta(
            cellX: -12, cellY: 34, fromRev: 5, toRev: 11,
            hasRazedMask: true, in mask, input, out byte[] packet));

        Assert.True(packet.Length <= DestructionNetProtocol.MaxPacketBytes);
        Assert.True(DestructionNetProtocol.TryDecodeCellDelta(packet, out NetStructureCellDelta decoded));

        Assert.Equal(-12, decoded.CellX);
        Assert.Equal(34, decoded.CellY);
        Assert.Equal(5u, decoded.FromRev);
        Assert.Equal(11u, decoded.ToRev);
        Assert.True(decoded.HasRazedMask);
        Assert.Equal(mask, decoded.RazedMask);
        Assert.Equal(5, decoded.Entries.Length);

        var byId = new Dictionary<ulong, BuildingDamageFlags>();
        foreach (BuildingWireEntry e in decoded.Entries)
        {
            byId[e.Id] = e.Flags;
        }

        Assert.Equal(new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 3), byId[osm1]);
        Assert.Equal(new BuildingDamageFlags(DamageStage.Rubble, FireState.Smouldering, 1), byId[tower1]);
        Assert.Equal(new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 2), byId[osm2]);
        Assert.Equal(new BuildingDamageFlags(DamageStage.Light, FireState.None, 1), byId[proc1]);
        Assert.Equal(new BuildingDamageFlags(DamageStage.Rubble, FireState.BurnedOut, 3), byId[proc2]);
    }

    [Fact]
    public void CellDelta_ReturnsFalseWhenPayloadExceedsMtu()
    {
        // 200 procedural entries = 1,800+ bytes > 1,100 B MTU -> delta must decline so caller uses CellFull.
        var entries = new BuildingWireEntry[200];
        for (int i = 0; i < entries.Length; i++)
        {
            entries[i] = new BuildingWireEntry(
                StructureIdentity.ProceduralBit | (ulong)(i + 1) * 0x10001UL,
                new BuildingDamageFlags(DamageStage.Rubble, FireState.BurnedOut, 1));
        }

        RazedSectorMask empty = default;
        Assert.False(DestructionNetProtocol.TryEncodeCellDelta(
            0, 0, 1, 201, false, in empty, entries, out byte[] packet));
        Assert.Empty(packet);
    }

    [Fact]
    public void CellFull_Chunks1024CapCellWithinMtuAndReassemblesOutOfOrder()
    {
        // Realistic dense London/Caen cell at the owner's 1,024-building cap (delta ~16..48).
        var entries = new BuildingWireEntry[WorldDestructionState.DefaultMaxTrackedPerCell];
        ulong fp = 20_000_000UL;
        for (int i = 0; i < entries.Length; i++)
        {
            fp += (ulong)(1 + (i * 17 % 47));
            bool isTower = (i % 64) == 7;
            ulong id = (fp << 3) | (isTower ? 7UL : 0UL);
            var flags = new BuildingDamageFlags(
                (DamageStage)(1 + (i % 3)),
                (FireState)(i % 4),
                (byte)(i & 3));
            entries[i] = new BuildingWireEntry(id, flags);
        }

        var mask = default(RazedSectorMask);
        mask.Set(3, 4);
        mask.Set(12, 9);

        byte[][] chunks = DestructionNetProtocol.EncodeCellFullChunks(
            cellX: 7, cellY: 131, toRev: 1500, in mask, entries);

        Assert.InRange(chunks.Length, 2, 4);
        int totalBytes = 0;
        for (int i = 0; i < chunks.Length; i++)
        {
            Assert.True(chunks[i].Length <= DestructionNetProtocol.MaxPacketBytes,
                $"Chunk {i} exceeded MTU: {chunks[i].Length} B");
            totalBytes += chunks[i].Length;
        }

        // Dense OSM delta-varint should stay compact (< 3.5 B/building including headers + mask).
        Assert.True(totalBytes < 3600, $"Expected compact delta-varint total < 3600 B, got {totalBytes} B");

        // Reassemble out-of-order with a duplicate chunk.
        var reassembler = new CellFullReassembler();
        bool completed = false;
        uint completedRev = 0;
        RazedSectorMask completedMask = default;
        BuildingWireEntry[] completedEntries = Array.Empty<BuildingWireEntry>();

        // Deliver last chunk first, duplicate it, then deliver remaining in reverse order.
        var deliveryOrder = new List<int>();
        for (int i = chunks.Length - 1; i >= 0; i--)
        {
            deliveryOrder.Add(i);
            if (i == chunks.Length - 1)
            {
                deliveryOrder.Add(i); // duplicate
            }
        }

        for (int k = 0; k < deliveryOrder.Count; k++)
        {
            int idx = deliveryOrder[k];
            Assert.True(DestructionNetProtocol.TryDecodeCellFullChunk(chunks[idx], out NetStructureCellFullChunk chunk));
            bool done = reassembler.TryAddChunk(in chunk, out completedRev, out completedMask, out completedEntries);
            if (k < deliveryOrder.Count - 1)
            {
                Assert.False(done);
            }
            else
            {
                completed = done;
            }
        }

        Assert.True(completed);
        Assert.Equal(0, reassembler.PendingCount);
        Assert.Equal(1500u, completedRev);
        Assert.Equal(mask, completedMask);
        Assert.Equal(entries.Length, completedEntries.Length);
        for (int i = 0; i < entries.Length; i++)
        {
            Assert.Equal(entries[i], completedEntries[i]);
        }
    }

    [Fact]
    public void CellFull_Chunks1024ProceduralBuildingsWithinMtu()
    {
        var entries = new BuildingWireEntry[1024];
        for (int i = 0; i < entries.Length; i++)
        {
            ulong id = StructureIdentity.ProceduralBit | ((ulong)(i + 1) * 0x0000_0100_0001_0001UL);
            entries[i] = new BuildingWireEntry(id, new BuildingDamageFlags(DamageStage.Rubble, FireState.None, 2));
        }

        RazedSectorMask empty = default;
        byte[][] chunks = DestructionNetProtocol.EncodeCellFullChunks(40, -15, 42, in empty, entries);
        Assert.True(chunks.Length >= 9);
        foreach (byte[] chunk in chunks)
        {
            Assert.True(chunk.Length <= DestructionNetProtocol.MaxPacketBytes);
        }

        var reassembler = new CellFullReassembler();
        BuildingWireEntry[] merged = Array.Empty<BuildingWireEntry>();
        bool done = false;
        foreach (byte[] raw in chunks)
        {
            Assert.True(DestructionNetProtocol.TryDecodeCellFullChunk(raw, out NetStructureCellFullChunk c));
            done = reassembler.TryAddChunk(in c, out _, out _, out merged);
        }

        Assert.True(done);
        Assert.Equal(1024, merged.Length);
    }

    [Fact]
    public void CellFullReassembler_SupersedesOlderRevisionAndIgnoresStale()
    {
        var reassembler = new CellFullReassembler();
        var entriesRev10 = new BuildingWireEntry[700];
        var entriesRev20 = new BuildingWireEntry[700];
        for (int i = 0; i < 700; i++)
        {
            ulong id = (ulong)(i * 100 + 100) << 3;
            entriesRev10[i] = new BuildingWireEntry(id, new BuildingDamageFlags(DamageStage.Light, FireState.None, 0));
            entriesRev20[i] = new BuildingWireEntry(id, new BuildingDamageFlags(DamageStage.Rubble, FireState.BurnedOut, 1));
        }

        RazedSectorMask empty = default;
        byte[][] rev10Chunks = DestructionNetProtocol.EncodeCellFullChunks(1, 2, 10, in empty, entriesRev10);
        byte[][] rev20Chunks = DestructionNetProtocol.EncodeCellFullChunks(1, 2, 20, in empty, entriesRev20);
        Assert.True(rev10Chunks.Length >= 2);
        Assert.True(rev20Chunks.Length >= 2);

        // Start rev 10 with chunk 0 only.
        Assert.True(DestructionNetProtocol.TryDecodeCellFullChunk(rev10Chunks[0], out var r10c0));
        Assert.False(reassembler.TryAddChunk(in r10c0, out _, out _, out _));

        // Now rev 20 chunk 0 arrives and supersedes rev 10.
        Assert.True(DestructionNetProtocol.TryDecodeCellFullChunk(rev20Chunks[0], out var r20c0));
        Assert.False(reassembler.TryAddChunk(in r20c0, out _, out _, out _));

        // Late stale rev 10 chunk 1 must be ignored.
        Assert.True(DestructionNetProtocol.TryDecodeCellFullChunk(rev10Chunks[1], out var r10c1));
        Assert.False(reassembler.TryAddChunk(in r10c1, out _, out _, out _));

        // Remaining rev 20 chunks finish cleanly with rev 20.
        uint doneRev = 0;
        BuildingWireEntry[] doneEntries = Array.Empty<BuildingWireEntry>();
        bool done = false;
        for (int i = 1; i < rev20Chunks.Length; i++)
        {
            Assert.True(DestructionNetProtocol.TryDecodeCellFullChunk(rev20Chunks[i], out var c));
            done = reassembler.TryAddChunk(in c, out doneRev, out _, out doneEntries);
        }

        Assert.True(done);
        Assert.Equal(20u, doneRev);
        Assert.Equal(DamageStage.Rubble, doneEntries[0].Flags.Stage);
    }

    [Fact]
    public void BlockSummary_RoundTripsGridAndChurchTowersWithinMtu()
    {
        byte[] grid = new byte[16 * 16];
        for (int i = 0; i < grid.Length; i++)
        {
            grid[i] = (byte)((i * 37) & 0xFF);
        }

        // Feed 400 church towers to prove MTU truncation keeps packet <= 1,100 B cleanly.
        var towers = new BuildingWireEntry[400];
        for (int i = 0; i < towers.Length; i++)
        {
            ulong towerId = ((ulong)(500_000 + i * 23) << 3) | StructureIdentity.ChurchTowerPart;
            towers[i] = new BuildingWireEntry(towerId, new BuildingDamageFlags(DamageStage.Rubble, FireState.None, 0));
        }

        byte[] packet = DestructionNetProtocol.EncodeBlockSummary(3, -5, 99, 16, grid, towers);
        Assert.True(packet.Length <= DestructionNetProtocol.MaxPacketBytes);
        Assert.True(DestructionNetProtocol.TryDecodeBlockSummary(packet, out NetStructureBlockSummary decoded));

        Assert.Equal(3, decoded.BlockX);
        Assert.Equal(-5, decoded.BlockY);
        Assert.Equal(99u, decoded.BlockRev);
        Assert.Equal(16, decoded.GridSize);
        Assert.Equal(grid, decoded.DamageGrid);
        Assert.True(decoded.DestroyedTowers.Length > 100);
        foreach (BuildingWireEntry t in decoded.DestroyedTowers)
        {
            Assert.True(StructureIdentity.IsChurchTower(t.Id));
            Assert.Equal(DamageStage.Rubble, t.Flags.Stage);
        }
    }

    [Fact]
    public void Landmarks_ChunksAll264LandmarksWithinMtuAndReassembles()
    {
        var landmarks = new BuildingWireEntry[264];
        for (int i = 0; i < landmarks.Length; i++)
        {
            ulong key = StructureIdentity.LandmarkKeyBase | (uint)(0x1000_0000u + i * 9719u);
            landmarks[i] = new BuildingWireEntry(key, new BuildingDamageFlags(DamageStage.Gutted, FireState.Smouldering, (byte)(i & 3)));
        }

        byte[][] chunks = DestructionNetProtocol.EncodeLandmarkChunks(77, isFullSnapshot: true, landmarks);
        Assert.True(chunks.Length >= 1);
        foreach (byte[] raw in chunks)
        {
            Assert.True(raw.Length <= DestructionNetProtocol.MaxPacketBytes);
        }

        var reassembler = new LandmarkFullReassembler();
        uint rev = 0;
        bool isFull = false;
        BuildingWireEntry[] merged = Array.Empty<BuildingWireEntry>();
        bool done = false;
        for (int i = chunks.Length - 1; i >= 0; i--)
        {
            Assert.True(DestructionNetProtocol.TryDecodeLandmarkChunk(chunks[i], out var c));
            done = reassembler.TryAddChunk(in c, out rev, out isFull, out merged);
        }

        Assert.True(done);
        Assert.Equal(77u, rev);
        Assert.True(isFull);
        Assert.Equal(264, merged.Length);
        for (int i = 0; i < landmarks.Length; i++)
        {
            Assert.Equal(landmarks[i], merged[i]);
        }
    }

    [Fact]
    public void Ack_RoundTripsAndClampsToMtu()
    {
        var cells = new NetStructureCellAck[80]; // exceeds MaxAckCells = 56
        for (int i = 0; i < cells.Length; i++)
        {
            cells[i] = new NetStructureCellAck(i - 40, i * 2, (uint)(i + 1));
        }

        var blocks = new NetStructureBlockAck[40]; // exceeds MaxAckBlocks = 24
        for (int i = 0; i < blocks.Length; i++)
        {
            blocks[i] = new NetStructureBlockAck(i - 10, -i, (uint)(i + 10));
        }

        byte[] packet = DestructionNetProtocol.EncodeAck(true, 123u, cells, blocks);
        Assert.True(packet.Length <= DestructionNetProtocol.MaxPacketBytes);
        Assert.True(DestructionNetProtocol.TryDecodeAck(packet, out NetStructureAck decoded));

        Assert.True(decoded.HasLandmarkRev);
        Assert.Equal(123u, decoded.LandmarkRev);
        Assert.Equal(DestructionNetProtocol.MaxAckCells, decoded.Cells.Length);
        Assert.Equal(DestructionNetProtocol.MaxAckBlocks, decoded.Blocks.Length);
        Assert.Equal(cells[0], decoded.Cells[0]);
        Assert.Equal(blocks[0], decoded.Blocks[0]);
    }

    [Fact]
    public void Detonation_RoundTripsAndRejectsNonFiniteOrNegative()
    {
        var det = new NetStructureDetonation
        {
            Position = new Vec3(4_200_123.5, -24_500.25, 4_790_000.75),
            DamageRadiusM = 22.0f,
            ExplosiveMassKg = 204.0f,
            IsEcef = true,
        };

        byte[] packet = DestructionNetProtocol.EncodeDetonation(in det);
        Assert.Equal(DestructionNetProtocol.DetonationPacketSize, packet.Length);
        Assert.True(DestructionNetProtocol.TryDecodeDetonation(packet, out NetStructureDetonation decoded));
        Assert.Equal(det.Position, decoded.Position);
        Assert.Equal(det.DamageRadiusM, decoded.DamageRadiusM);
        Assert.Equal(det.ExplosiveMassKg, decoded.ExplosiveMassKg);
        Assert.True(decoded.IsEcef);

        byte[] nanPacket = DestructionNetProtocol.EncodeDetonation(new NetStructureDetonation
        {
            Position = new Vec3(double.NaN, 0, 0),
            DamageRadiusM = 10f,
            ExplosiveMassKg = 50f,
        });
        Assert.False(DestructionNetProtocol.TryDecodeDetonation(nanPacket, out _));

        byte[] negPacket = DestructionNetProtocol.EncodeDetonation(new NetStructureDetonation
        {
            Position = new Vec3(1, 2, 3),
            DamageRadiusM = -1f,
            ExplosiveMassKg = 50f,
        });
        Assert.False(DestructionNetProtocol.TryDecodeDetonation(negPacket, out _));

        // Extended 42 B packet carrying warhead, filler, medium, buried, fuel, event kind & impact dir.
        var ext = new NetStructureDetonation
        {
            Position = new Vec3(4_200_123.5, -24_500.25, 4_790_000.75),
            DamageRadiusM = 12.0f,
            ExplosiveMassKg = 32.0f,
            IsEcef = true,
            Warhead = IronSkies.FlightModel.Combat.WarheadClass.SemiArmorPiercing,
            Filler = IronSkies.FlightModel.Combat.ExplosiveFillerKind.Amatol,
            Medium = IronSkies.FlightModel.Combat.ImpactMediumKind.UrbanStructure,
            IsBuriedOrInterior = true,
            ImpactDirection = new Vec3(0.0, 0.6, -0.8),
            FuelMassKg = 230.4f,
            EventKind = IronSkies.FlightModel.Combat.DetonationEventKind.FuelDeflagration,
        };
        byte[] extPacket = DestructionNetProtocol.EncodeDetonation(in ext);
        Assert.Equal(DestructionNetProtocol.DetonationExtendedPacketSize, extPacket.Length);
        Assert.True(extPacket.Length <= 42);
        Assert.True(DestructionNetProtocol.TryDecodeDetonation(extPacket, out NetStructureDetonation extDec));
        Assert.Equal(ext.Warhead, extDec.Warhead);
        Assert.Equal(ext.Filler, extDec.Filler);
        Assert.Equal(ext.Medium, extDec.Medium);
        Assert.True(extDec.IsBuriedOrInterior);
        Assert.Equal(ext.EventKind, extDec.EventKind);
        Assert.InRange(extDec.FuelMassKg, 230.2f, 230.6f);
        Assert.InRange(extDec.ImpactDirection.Y, 0.58, 0.62);
        Assert.InRange(extDec.ImpactDirection.Z, -0.82, -0.78);

        // Corrupt enum byte must be rejected.
        byte[] badEnum = (byte[])extPacket.Clone();
        badEnum[36] = 99;
        Assert.False(DestructionNetProtocol.TryDecodeDetonation(badEnum, out _));
        // Wrong length with extended flag must be rejected.
        byte[] badLen = (byte[])packet.Clone();
        badLen[2] |= 1 << 1;
        Assert.False(DestructionNetProtocol.TryDecodeDetonation(badLen, out _));
    }

    [Fact]
    public void Compat_RoundTripsAndDetectsVersionMismatch()
    {
        var ok = new NetStructureCompat
        {
            ProtocolVersion = DestructionNetProtocol.ProtocolVersion,
            SourcePinFingerprint = 0xCAFE_BABE_1234_5678UL,
            RegionCount = 44,
            MaxTrackedPerCell = 1024,
        };
        byte[] packet = DestructionNetProtocol.EncodeCompat(in ok);
        Assert.Equal(DestructionNetProtocol.CompatPacketSize, packet.Length);
        Assert.True(DestructionNetProtocol.TryDecodeCompat(packet, out NetStructureCompat decoded));
        Assert.True(decoded.IsVersionCompatible);
        Assert.Equal(ok.SourcePinFingerprint, decoded.SourcePinFingerprint);
        Assert.Equal((ushort)44, decoded.RegionCount);
        Assert.Equal((ushort)1024, decoded.MaxTrackedPerCell);

        // Version 2 packet still decodes header cleanly so caller can report exact version mismatch.
        var wrong = ok with { ProtocolVersion = 2 };
        byte[] wrongPacket = DestructionNetProtocol.EncodeCompat(in wrong);
        Assert.True(DestructionNetProtocol.TryDecodeCompat(wrongPacket, out NetStructureCompat decodedWrong));
        Assert.False(decodedWrong.IsVersionCompatible);
        Assert.Equal((byte)2, decodedWrong.ProtocolVersion);
    }

    [Fact]
    public void MalformedAndFuzzedPackets_NeverCrashDecoders()
    {
        var rng = new Random(0x0022_D31F);
        byte[] types =
        {
            DestructionNetProtocol.TypeStructCellDelta,
            DestructionNetProtocol.TypeStructCellFull,
            DestructionNetProtocol.TypeStructBlockSummary,
            DestructionNetProtocol.TypeStructLandmarks,
            DestructionNetProtocol.TypeStructAck,
            DestructionNetProtocol.TypeStructDetonation,
            DestructionNetProtocol.TypeStructCompat,
        };

        // 1. Empty, 1-byte, oversized (> MaxPacketBytes)
        Assert.False(DestructionNetProtocol.TryDecodeCellDelta(ReadOnlySpan<byte>.Empty, out _));
        Assert.False(DestructionNetProtocol.TryDecodeCellFullChunk(new byte[1200], out _));
        Assert.False(DestructionNetProtocol.TryDecodeBlockSummary(new byte[] { 20, 1 }, out _));
        Assert.False(DestructionNetProtocol.TryDecodeLandmarkChunk(new byte[] { 21, 1 }, out _));
        Assert.False(DestructionNetProtocol.TryDecodeAck(new byte[] { 22, 1 }, out _));
        Assert.False(DestructionNetProtocol.TryDecodeDetonation(new byte[] { 23, 1 }, out _));
        Assert.False(DestructionNetProtocol.TryDecodeCompat(new byte[] { 24, 1 }, out _));

        // 2. Truncations and trailing-byte mutations of valid packets.
        RazedSectorMask mask = default;
        mask.Set(1, 2);
        BuildingWireEntry[] sample = { new(1000UL << 3, new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 1)) };
        Assert.True(DestructionNetProtocol.TryEncodeCellDelta(0, 0, 0, 1, true, in mask, sample, out byte[] validDelta));
        for (int len = 0; len < validDelta.Length; len++)
        {
            Assert.False(DestructionNetProtocol.TryDecodeCellDelta(validDelta.AsSpan(0, len), out _));
        }

        byte[] trailing = new byte[validDelta.Length + 1];
        Array.Copy(validDelta, trailing, validDelta.Length);
        Assert.False(DestructionNetProtocol.TryDecodeCellDelta(trailing, out _));

        // Bad protocol version rejected on operational types.
        byte[] badVer = (byte[])validDelta.Clone();
        badVer[1] = 99;
        Assert.False(DestructionNetProtocol.TryDecodeCellDelta(badVer, out _));

        // 3. 5,000 fuzzed packets across all types: must never throw.
        for (int i = 0; i < 5000; i++)
        {
            int len = rng.Next(0, 1150);
            byte[] buf = new byte[len];
            rng.NextBytes(buf);
            if (len >= 2 && (i & 1) == 0)
            {
                buf[0] = types[i % types.Length];
                buf[1] = DestructionNetProtocol.ProtocolVersion;
            }

            _ = DestructionNetProtocol.TryDecodeCellDelta(buf, out _);
            _ = DestructionNetProtocol.TryDecodeCellFullChunk(buf, out _);
            _ = DestructionNetProtocol.TryDecodeBlockSummary(buf, out _);
            _ = DestructionNetProtocol.TryDecodeLandmarkChunk(buf, out _);
            _ = DestructionNetProtocol.TryDecodeAck(buf, out _);
            _ = DestructionNetProtocol.TryDecodeDetonation(buf, out _);
            _ = DestructionNetProtocol.TryDecodeCompat(buf, out _);
        }
    }

    [Fact]
    public void WorldDestructionState_WireApplyMatchesServerWireStateHash()
    {
        var server = new WorldDestructionState(maxTrackedPerCell: 8);
        var client = new WorldDestructionState(maxTrackedPerCell: 8);

        // Damage 12 buildings in cell (0, -3) so cap=8 triggers razed-sector promotion.
        for (int i = 0; i < 12; i++)
        {
            server.ApplyBuildingDamage(new BuildingDamageRequest
            {
                CellX = 0,
                CellY = -3,
                CanonicalId = (ulong)(50_000 + i * 5) << 3,
                LocalEastM = 100.0 + (i % 6) * 10.0,
                LocalNorthM = 100.0 + (i / 6) * 200.0,
                ArchetypeIndex = 4, // house (600 HP)
                BlastDamage = 900.0,
                BreachVariant = (byte)(i & 3),
                Tick = 100u,
            });
        }

        ulong lmKey = StructureIdentity.LandmarkKeyBase | 0x1234_5678u;
        server.ApplyLandmarkDamage(lmKey, "abbey", 3000.0, 2, 100u);

        // Encode full cell snapshot + landmarks and apply to client.
        var buf = new BuildingWireEntry[16];
        int count = server.CopyCellWireEntries(0, -3, buf);
        RazedSectorMask mask = server.GetRazedMask(0, -3);
        uint rev = server.GetCellRevision(0, -3);
        Assert.False(mask.IsEmpty);

        byte[][] cellChunks = DestructionNetProtocol.EncodeCellFullChunks(0, -3, rev, in mask, buf.AsSpan(0, count));
        var reassembler = new CellFullReassembler();
        foreach (byte[] raw in cellChunks)
        {
            Assert.True(DestructionNetProtocol.TryDecodeCellFullChunk(raw, out var chunk));
            if (reassembler.TryAddChunk(in chunk, out uint cRev, out RazedSectorMask cMask, out var cEntries))
            {
                Assert.True(client.ApplyWireCellFull(0, -3, cRev, in cMask, cEntries));
            }
        }

        int lmCount = server.CopyLandmarkWireEntries(buf);
        byte[][] lmChunks = DestructionNetProtocol.EncodeLandmarkChunks(server.LandmarkRevision, true, buf.AsSpan(0, lmCount));
        var lmReassembler = new LandmarkFullReassembler();
        foreach (byte[] raw in lmChunks)
        {
            Assert.True(DestructionNetProtocol.TryDecodeLandmarkChunk(raw, out var chunk));
            if (lmReassembler.TryAddChunk(in chunk, out uint lRev, out bool isFull, out var lEntries))
            {
                Assert.True(client.ApplyWireLandmarks(lRev, isFull, lEntries));
            }
        }

        Assert.Equal(server.CellWireStateHash(0, -3), client.CellWireStateHash(0, -3));
        Assert.Equal(server.WireStateHash(), client.WireStateHash());
        Assert.Equal(server.GetRazedMask(0, -3), client.GetRazedMask(0, -3));
        Assert.Equal(server.GetLandmarkFlags(lmKey), client.GetLandmarkFlags(lmKey));

        // Block summary for block (0, -1) containing cell (0, -3) must report non-zero damage.
        byte[] grid = new byte[16 * 16];
        var towers = new BuildingWireEntry[32];
        Assert.True(server.TryComputeBlockSummary(0, -1, 16, grid, towers, out _, out uint blockRev));
        Assert.Equal(rev, blockRev);
        Assert.Contains(grid, b => b > 0);
    }

    [Fact]
    public void SourcePinFingerprint_MatchesAcrossDifferentBinaryCellsAndChangesWhenPinChanges()
    {
        string tempRootA = System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"is-fp-a-{Guid.NewGuid():N}");
        string tempRootB = System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"is-fp-b-{Guid.NewGuid():N}");
        string tempRootC = System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"is-fp-c-{Guid.NewGuid():N}");

        try
        {
            WriteSyntheticBundle(tempRootA, osmSha: "98fb87f001cc", cellRecordCount: 10, landmarkKey: 0xF000_0000_0000_0001UL);
            // Bundle B has the EXACT SAME source pins + landmark keys, but different cell list/counts (simulating cross-host vs local).
            WriteSyntheticBundle(tempRootB, osmSha: "98fb87f001cc", cellRecordCount: 99, landmarkKey: 0xF000_0000_0000_0001UL);
            // Bundle C has a DIFFERENT OSM PBF SHA-256 pin.
            WriteSyntheticBundle(tempRootC, osmSha: "deadbeefcafe", cellRecordCount: 10, landmarkKey: 0xF000_0000_0000_0001UL);

            var flatGround = new FlatGround();
            StructureObstacleField fieldA = StructureObstacleField.Discover(tempRootA, flatGround)!;
            StructureObstacleField fieldB = StructureObstacleField.Discover(tempRootB, flatGround)!;
            StructureObstacleField fieldC = StructureObstacleField.Discover(tempRootC, flatGround)!;

            Assert.NotNull(fieldA);
            Assert.NotNull(fieldB);
            Assert.NotNull(fieldC);
            Assert.NotEqual(0UL, fieldA.SourcePinFingerprint);
            Assert.Equal(fieldA.SourcePinFingerprint, fieldB.SourcePinFingerprint);
            Assert.NotEqual(fieldA.SourcePinFingerprint, fieldC.SourcePinFingerprint);
            Assert.True(fieldA.LandmarkPositions.ContainsKey(0xF000_0000_0000_0001UL));
        }
        finally
        {
            if (System.IO.Directory.Exists(tempRootA)) System.IO.Directory.Delete(tempRootA, true);
            if (System.IO.Directory.Exists(tempRootB)) System.IO.Directory.Delete(tempRootB, true);
            if (System.IO.Directory.Exists(tempRootC)) System.IO.Directory.Delete(tempRootC, true);
        }
    }

    private sealed class FlatGround : IGroundSurface
    {
        public double HeightAt(double east, double north) => 0.0;
    }

    private static void WriteSyntheticBundle(string root, string osmSha, int cellRecordCount, ulong landmarkKey)
    {
        string structDir = System.IO.Path.Combine(root, "test-region-1944", "structures");
        System.IO.Directory.CreateDirectory(structDir);

        string manifest = $$"""
            {
              "version": 2,
              "cellSizeMeters": 2000.0,
              "era": "normandy",
              "year": 1944,
              "registry": ["test-region-1944"],
              "sources": {
                "osm": [
                  { "region": "europe/france/basse-normandie", "sha256": "{{osmSha}}" }
                ],
                "ghsl": {
                  "product": "GHS_BUILT_S_E1975",
                  "version": "V1-0",
                  "sha256": { "R4_C18": "aaa111", "R4_C19": "bbb222" }
                }
              },
              "cells": [
                { "x": 0, "y": 0, "file": "cells/c_0_0.bin", "records": {{cellRecordCount}} }
              ]
            }
            """;
        System.IO.File.WriteAllText(System.IO.Path.Combine(structDir, "manifest.json"), manifest);

        string landmarks = $$"""
            {
              "version": 1,
              "landmarks": [
                {
                  "key": {{landmarkKey}},
                  "id": "test-abbey",
                  "kind": "abbey",
                  "style": "romanesque",
                  "height_m": 20.0,
                  "centre": [1000.0, -5000.0],
                  "ring": [[990.0, -5010.0], [1010.0, -5010.0], [1010.0, -4990.0], [990.0, -4990.0]]
                }
              ]
            }
            """;
        System.IO.File.WriteAllText(System.IO.Path.Combine(structDir, "landmarks.json"), landmarks);
    }
}
