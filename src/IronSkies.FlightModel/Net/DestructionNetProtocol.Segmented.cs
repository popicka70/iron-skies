using System;
using System.Buffers.Binary;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Net;

/// <summary>
/// Decoded <see cref="DestructionNetProtocol.TypeStructSegmented"/> (type 25) chunk for
/// multi-section bridges and dams (spec 0040, ADR-0023).
/// </summary>
public readonly struct NetStructureSegmentedChunk
{
    public uint SegmentedRev { get; init; }
    public byte ChunkIndex { get; init; }
    public byte ChunkCount { get; init; }
    public bool IsFullSnapshot { get; init; }
    public SegmentedStructureSnapshot[] Entries { get; init; }
}

public static partial class DestructionNetProtocol
{
    private const int SegmentedHeaderSize = 10; // type(1)+ver(1)+rev(4)+idx(1)+cnt(1)+flags(1)+count(1)
    private const int SegmentedEntrySize = 27;  // id(8)+kind(1)+secs(1)+stages(2)+piers(2)+fire(1)+breach(4)+age(4)+drawdown(4)
    private const int MaxSegmentedEntriesPerPacket = (MaxPacketBytes - SegmentedHeaderSize) / SegmentedEntrySize; // 40

    private const byte FlagFullSegmentedSnapshot = 1 << 0;

    public static byte[] EncodeAck(
        bool hasLandmarkRev,
        uint landmarkRev,
        bool hasSegmentedRev,
        uint segmentedRev,
        ReadOnlySpan<NetStructureCellAck> cells,
        ReadOnlySpan<NetStructureBlockAck> blocks)
    {
        int cellCount = System.Math.Min(cells.Length, MaxAckCells);
        int blockCount = System.Math.Min(blocks.Length, MaxAckBlocks);
        int size = 3 + (hasLandmarkRev ? 4 : 0) + (hasSegmentedRev ? 4 : 0) + 1 + cellCount * 12 + 1 + blockCount * 12;
        byte[] data = new byte[size];
        Span<byte> span = data;
        span[0] = TypeStructAck;
        span[1] = ProtocolVersion;
        span[2] = (byte)((hasLandmarkRev ? FlagHasLandmarkRev : 0) | (hasSegmentedRev ? FlagHasSegmentedRev : 0));

        int offset = 3;
        if (hasLandmarkRev)
        {
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(offset), landmarkRev);
            offset += 4;
        }

        if (hasSegmentedRev)
        {
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(offset), segmentedRev);
            offset += 4;
        }

        span[offset++] = (byte)cellCount;
        for (int i = 0; i < cellCount; i++)
        {
            BinaryPrimitives.WriteInt32LittleEndian(span.Slice(offset), cells[i].CellX);
            BinaryPrimitives.WriteInt32LittleEndian(span.Slice(offset + 4), cells[i].CellY);
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(offset + 8), cells[i].AckedRev);
            offset += 12;
        }

        span[offset++] = (byte)blockCount;
        for (int i = 0; i < blockCount; i++)
        {
            BinaryPrimitives.WriteInt32LittleEndian(span.Slice(offset), blocks[i].BlockX);
            BinaryPrimitives.WriteInt32LittleEndian(span.Slice(offset + 4), blocks[i].BlockY);
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(offset + 8), blocks[i].AckedRev);
            offset += 12;
        }

        return data;
    }

    private static bool TryDecodeAckCore(ReadOnlySpan<byte> data, out NetStructureAck ack)
    {
        ack = default;
        if (data.Length < 5 || data.Length > MaxPacketBytes)
        {
            return false;
        }

        if (data[0] != TypeStructAck || data[1] != ProtocolVersion)
        {
            return false;
        }

        byte flags = data[2];
        if ((flags & ~(FlagHasLandmarkRev | FlagHasSegmentedRev)) != 0)
        {
            return false;
        }

        bool hasLm = (flags & FlagHasLandmarkRev) != 0;
        bool hasSeg = (flags & FlagHasSegmentedRev) != 0;
        int offset = 3;
        uint lmRev = 0;
        uint segRev = 0;

        if (hasLm)
        {
            if (data.Length - offset < 4) return false;
            lmRev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(offset));
            offset += 4;
        }

        if (hasSeg)
        {
            if (data.Length - offset < 4) return false;
            segRev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(offset));
            offset += 4;
        }

        if (offset >= data.Length)
        {
            return false;
        }

        int cellCount = data[offset++];
        if (cellCount > MaxAckCells || data.Length - offset < cellCount * 12 + 1)
        {
            return false;
        }

        var cells = cellCount == 0 ? Array.Empty<NetStructureCellAck>() : new NetStructureCellAck[cellCount];
        for (int i = 0; i < cellCount; i++)
        {
            int cx = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset));
            int cy = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset + 4));
            uint rev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(offset + 8));
            cells[i] = new NetStructureCellAck(cx, cy, rev);
            offset += 12;
        }

        int blockCount = data[offset++];
        if (blockCount > MaxAckBlocks || data.Length - offset != blockCount * 12)
        {
            return false;
        }

        var blocks = blockCount == 0 ? Array.Empty<NetStructureBlockAck>() : new NetStructureBlockAck[blockCount];
        for (int i = 0; i < blockCount; i++)
        {
            int bx = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset));
            int by = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset + 4));
            uint rev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(offset + 8));
            blocks[i] = new NetStructureBlockAck(bx, by, rev);
            offset += 12;
        }

        ack = new NetStructureAck
        {
            HasLandmarkRev = hasLm,
            LandmarkRev = lmRev,
            HasSegmentedRev = hasSeg,
            SegmentedRev = segRev,
            Cells = cells,
            Blocks = blocks,
        };
        return true;
    }

    public static byte[][] EncodeSegmentedChunks(
        uint segmentedRev,
        bool isFullSnapshot,
        ReadOnlySpan<SegmentedStructureSnapshot> entries)
    {
        if (segmentedRev == 0)
        {
            return Array.Empty<byte[]>();
        }

        if (entries.Length == 0)
        {
            byte[] empty = new byte[SegmentedHeaderSize];
            empty[0] = TypeStructSegmented;
            empty[1] = ProtocolVersion;
            BinaryPrimitives.WriteUInt32LittleEndian(empty.AsSpan(2), segmentedRev);
            empty[6] = 0;
            empty[7] = 1;
            empty[8] = isFullSnapshot ? FlagFullSegmentedSnapshot : (byte)0;
            empty[9] = 0;
            return new[] { empty };
        }

        int chunkCount = (entries.Length + MaxSegmentedEntriesPerPacket - 1) / MaxSegmentedEntriesPerPacket;
        chunkCount = System.Math.Min(chunkCount, MaxFullChunks);
        var packets = new byte[chunkCount][];

        int pos = 0;
        for (int c = 0; c < chunkCount; c++)
        {
            int remaining = entries.Length - pos;
            int take = System.Math.Min(remaining, MaxSegmentedEntriesPerPacket);
            byte[] data = new byte[SegmentedHeaderSize + take * SegmentedEntrySize];
            Span<byte> span = data;
            span[0] = TypeStructSegmented;
            span[1] = ProtocolVersion;
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(2), segmentedRev);
            span[6] = (byte)c;
            span[7] = (byte)chunkCount;
            span[8] = isFullSnapshot ? FlagFullSegmentedSnapshot : (byte)0;
            span[9] = (byte)take;

            int offset = SegmentedHeaderSize;
            for (int i = 0; i < take; i++)
            {
                ref readonly SegmentedStructureSnapshot s = ref entries[pos++];
                BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(offset), s.CanonicalId);
                span[offset + 8] = (byte)s.Kind;
                span[offset + 9] = s.SectionCount;
                BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(offset + 10), s.StageBits);
                BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(offset + 12), s.PierCollapsedMask);
                span[offset + 14] = s.FireMask;
                BinaryPrimitives.WriteSingleLittleEndian(span.Slice(offset + 15), s.BreachFraction);
                BinaryPrimitives.WriteSingleLittleEndian(span.Slice(offset + 19), s.FloodAgeSeconds);
                BinaryPrimitives.WriteSingleLittleEndian(span.Slice(offset + 23), s.ReservoirDrawdownMeters);
                offset += SegmentedEntrySize;
            }

            packets[c] = data;
        }

        return packets;
    }

    public static bool TryDecodeSegmentedChunk(ReadOnlySpan<byte> data, out NetStructureSegmentedChunk chunk)
    {
        chunk = default;
        if (data.Length < SegmentedHeaderSize || data.Length > MaxPacketBytes)
        {
            return false;
        }

        if (data[0] != TypeStructSegmented || data[1] != ProtocolVersion)
        {
            return false;
        }

        uint rev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(2));
        byte chunkIndex = data[6];
        byte chunkCount = data[7];
        byte flags = data[8];
        byte count = data[9];
        if (rev == 0 || chunkCount == 0 || chunkCount > MaxFullChunks || chunkIndex >= chunkCount)
        {
            return false;
        }

        if ((flags & ~FlagFullSegmentedSnapshot) != 0 || count > MaxSegmentedEntriesPerPacket)
        {
            return false;
        }

        int expectedLen = SegmentedHeaderSize + count * SegmentedEntrySize;
        if (data.Length != expectedLen)
        {
            return false;
        }

        var entries = count == 0 ? Array.Empty<SegmentedStructureSnapshot>() : new SegmentedStructureSnapshot[count];
        int offset = SegmentedHeaderSize;
        for (int i = 0; i < count; i++)
        {
            ulong id = BinaryPrimitives.ReadUInt64LittleEndian(data.Slice(offset));
            var kind = (SegmentedKind)data[offset + 8];
            byte sections = data[offset + 9];
            ushort stages = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(offset + 10));
            ushort piers = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(offset + 12));
            byte fire = data[offset + 14];
            float breach = BinaryPrimitives.ReadSingleLittleEndian(data.Slice(offset + 15));
            float age = BinaryPrimitives.ReadSingleLittleEndian(data.Slice(offset + 19));
            float drawdown = BinaryPrimitives.ReadSingleLittleEndian(data.Slice(offset + 23));
            if (sections == 0 || sections > BridgeGeometry.MaxSections
                || !float.IsFinite(breach) || !float.IsFinite(age) || !float.IsFinite(drawdown))
            {
                return false;
            }

            entries[i] = new SegmentedStructureSnapshot(
                id, kind, sections, stages, piers, fire, rev, breach, age, drawdown);
            offset += SegmentedEntrySize;
        }

        chunk = new NetStructureSegmentedChunk
        {
            SegmentedRev = rev,
            ChunkIndex = chunkIndex,
            ChunkCount = chunkCount,
            IsFullSnapshot = (flags & FlagFullSegmentedSnapshot) != 0,
            Entries = entries,
        };
        return true;
    }
}

/// <summary>
/// Out-of-order chunk reassembler for <see cref="DestructionNetProtocol.TypeStructSegmented"/>.
/// </summary>
public sealed class SegmentedFullReassembler
{
    private uint _revision;
    private byte _chunkCount;
    private bool _isFullSnapshot;
    private ulong _receivedMask;
    private SegmentedStructureSnapshot[][] _chunks = Array.Empty<SegmentedStructureSnapshot[]>();

    public void Clear()
    {
        _revision = 0;
        _chunkCount = 0;
        _receivedMask = 0UL;
        _chunks = Array.Empty<SegmentedStructureSnapshot[]>();
    }

    public bool TryAddChunk(
        in NetStructureSegmentedChunk chunk,
        out uint completedRev,
        out bool isFullSnapshot,
        out SegmentedStructureSnapshot[] completedEntries)
    {
        completedRev = 0;
        isFullSnapshot = false;
        completedEntries = Array.Empty<SegmentedStructureSnapshot>();

        if (chunk.SegmentedRev == 0
            || chunk.ChunkCount == 0
            || chunk.ChunkCount > DestructionNetProtocol.MaxFullChunks
            || chunk.ChunkIndex >= chunk.ChunkCount)
        {
            return false;
        }

        if (chunk.ChunkCount == 1)
        {
            if (chunk.SegmentedRev < _revision)
            {
                return false;
            }

            Clear();
            completedRev = chunk.SegmentedRev;
            isFullSnapshot = chunk.IsFullSnapshot;
            completedEntries = chunk.Entries ?? Array.Empty<SegmentedStructureSnapshot>();
            return true;
        }

        if (chunk.SegmentedRev < _revision)
        {
            return false;
        }

        if (chunk.SegmentedRev > _revision
            || chunk.ChunkCount != _chunkCount
            || chunk.IsFullSnapshot != _isFullSnapshot)
        {
            _revision = chunk.SegmentedRev;
            _chunkCount = chunk.ChunkCount;
            _isFullSnapshot = chunk.IsFullSnapshot;
            _receivedMask = 0UL;
            _chunks = new SegmentedStructureSnapshot[chunk.ChunkCount][];
        }

        ulong bit = 1UL << chunk.ChunkIndex;
        if ((_receivedMask & bit) == 0UL)
        {
            _receivedMask |= bit;
            _chunks[chunk.ChunkIndex] = chunk.Entries ?? Array.Empty<SegmentedStructureSnapshot>();
        }

        ulong expectedMask = _chunkCount == 64 ? ulong.MaxValue : (1UL << _chunkCount) - 1UL;
        if (_receivedMask != expectedMask)
        {
            return false;
        }

        int total = 0;
        for (int i = 0; i < _chunkCount; i++)
        {
            total += _chunks[i].Length;
        }

        var merged = total == 0 ? Array.Empty<SegmentedStructureSnapshot>() : new SegmentedStructureSnapshot[total];
        int dst = 0;
        for (int i = 0; i < _chunkCount; i++)
        {
            SegmentedStructureSnapshot[] part = _chunks[i];
            Array.Copy(part, 0, merged, dst, part.Length);
            dst += part.Length;
        }

        completedRev = _revision;
        isFullSnapshot = _isFullSnapshot;
        completedEntries = merged;
        Clear();
        return true;
    }
}
