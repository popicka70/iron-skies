using System.Buffers.Binary;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Net;

/// <summary>Sub-kind for <see cref="RailNetProtocol.TypeRailCut"/> packets on ENet Channel 2.</summary>
public enum RailCutPacketKind : byte
{
    Delta = 0,
    FullChunk = 1,
    Ack = 2,
}

/// <summary>Fixed-size 12 B header of a <see cref="RailNetProtocol"/> packet.</summary>
public readonly record struct RailCutPacketHeader(
    RailCutPacketKind Kind,
    ushort EntryCount,
    uint Revision,
    byte ChunkIndex,
    byte ChunkCount);

/// <summary>Compact 20 B wire representation of one <see cref="RailCutEntry"/>.</summary>
public readonly record struct RailCutWireEntry(
    ulong EdgeId,
    uint DistanceMm,
    ushort RadiusCm,
    ushort SegmentIndex,
    uint CutTick)
{
    public double DistanceM => DistanceMm * 0.001;
    public double RadiusM => RadiusCm * 0.01;

    public static RailCutWireEntry FromEntry(in RailCutEntry entry)
    {
        uint distMm = (uint)DeterministicMath.Clamp(entry.DistanceM * 1000.0 + 0.5, 0.0, uint.MaxValue);
        ushort radCm = (ushort)DeterministicMath.Clamp(entry.RadiusM * 100.0 + 0.5, 0.0, ushort.MaxValue);
        return new RailCutWireEntry(entry.EdgeId, distMm, radCm, entry.SegmentIndex, entry.CutTick);
    }
}

/// <summary>
/// Standalone zero-allocation wire codec for <see cref="TypeRailCut"/> (31) on ENet Channel 2
/// (unreliable, revision-acked, <c>&lt;= 1,100 B</c>/packet, ADR-0032). Keeps <c>NetProtocol.cs</c>
/// and <c>DestructionNetProtocol.cs</c> untouched at their baseline size caps.
/// </summary>
public static class RailNetProtocol
{
    public const byte TypeRailCut = 31;
    public const int Channel = 2;
    public const int MaxPacketBytes = 1100;
    public const int HeaderBytes = 12;
    public const int EntryBytes = 20;
    public const int MaxEntriesPerPacket = (MaxPacketBytes - HeaderBytes) / EntryBytes; // 54

    public static int Encode(
        RailCutPacketKind kind,
        uint revision,
        byte chunkIndex,
        byte chunkCount,
        ReadOnlySpan<RailCutWireEntry> entries,
        Span<byte> destination)
    {
        if (entries.Length > MaxEntriesPerPacket)
        {
            throw new ArgumentOutOfRangeException(nameof(entries), $"Max {MaxEntriesPerPacket} entries per packet.");
        }

        int totalBytes = HeaderBytes + entries.Length * EntryBytes;
        if (destination.Length < totalBytes)
        {
            throw new ArgumentException($"Destination must be at least {totalBytes} bytes.", nameof(destination));
        }

        destination[0] = TypeRailCut;
        destination[1] = (byte)kind;
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(2, 2), (ushort)entries.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(4, 4), revision);
        destination[8] = chunkIndex;
        destination[9] = chunkCount;
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(10, 2), 0);

        int pos = HeaderBytes;
        for (int i = 0; i < entries.Length; i++)
        {
            ref readonly RailCutWireEntry e = ref entries[i];
            BinaryPrimitives.WriteUInt64LittleEndian(destination.Slice(pos, 8), e.EdgeId); pos += 8;
            BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(pos, 4), e.DistanceMm); pos += 4;
            BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(pos, 2), e.RadiusCm); pos += 2;
            BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(pos, 2), e.SegmentIndex); pos += 2;
            BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(pos, 4), e.CutTick); pos += 4;
        }

        return totalBytes;
    }

    public static int EncodeAck(uint ackedRevision, Span<byte> destination) =>
        Encode(RailCutPacketKind.Ack, ackedRevision, 0, 1, ReadOnlySpan<RailCutWireEntry>.Empty, destination);

    public static bool TryDecode(
        ReadOnlySpan<byte> source,
        Span<RailCutWireEntry> entriesOut,
        out RailCutPacketHeader header)
    {
        header = default;
        if (source.Length < HeaderBytes || source.Length > MaxPacketBytes || source[0] != TypeRailCut)
        {
            return false;
        }

        byte kindRaw = source[1];
        if (kindRaw > (byte)RailCutPacketKind.Ack)
        {
            return false;
        }

        ushort count = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(2, 2));
        if (count > MaxEntriesPerPacket || count > entriesOut.Length)
        {
            return false;
        }

        int expectedBytes = HeaderBytes + count * EntryBytes;
        if (source.Length != expectedBytes)
        {
            return false;
        }

        uint revision = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(4, 4));
        byte chunkIndex = source[8];
        byte chunkCount = source[9];
        header = new RailCutPacketHeader((RailCutPacketKind)kindRaw, count, revision, chunkIndex, chunkCount);

        int pos = HeaderBytes;
        for (int i = 0; i < count; i++)
        {
            ulong edgeId = BinaryPrimitives.ReadUInt64LittleEndian(source.Slice(pos, 8)); pos += 8;
            uint distMm = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(pos, 4)); pos += 4;
            ushort radiusCm = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(pos, 2)); pos += 2;
            ushort segIdx = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(pos, 2)); pos += 2;
            uint cutTick = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(pos, 4)); pos += 4;
            entriesOut[i] = new RailCutWireEntry(edgeId, distMm, radiusCm, segIdx, cutTick);
        }

        return true;
    }
}
