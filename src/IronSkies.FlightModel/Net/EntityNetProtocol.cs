using System;
using System.Buffers.Binary;
using IronSkies.FlightModel.Traffic;

namespace IronSkies.FlightModel.Net;

/// <summary>One-shot entity event kinds carried in <see cref="EntityNetProtocol.TypeEntityEvent"/> (37).</summary>
public enum EntityEventKind : byte
{
    Hit = 0,
    Derail = 1,
    BoilerBurst = 2,
    DiveVent = 3,
    Kill = 4,
    FireStart = 5,
    HullBreak = 6,
}

public readonly record struct EntitySpawnEntry(
    ulong ActorId,
    uint ActorId32,
    uint ArchetypeId,
    uint RouteId,
    TrafficDomain Domain,
    TrafficFaction Faction,
    byte Flags,
    ushort AliveMask,
    ushort DamageSummary,
    int EastMeters,
    int NorthMeters,
    int AltitudeMeters,
    short HeadingCdeg,
    short SpeedCmS);

/// <summary>Compact 18-byte air proxy delta inside <see cref="EntityNetProtocol.TypeEntityStateDelta"/> (35).</summary>
public readonly record struct AirProxyDelta(
    uint ActorId32,
    int EastMeters,
    int NorthMeters,
    ushort AltitudeMeters,
    byte HeadingByte,
    byte SpeedByte,
    byte Flags);

/// <summary>Compact 18-byte road vehicle delta (within ADR-0036 14–22 B target).</summary>
public readonly record struct RoadVehicleDelta(
    uint ActorId32,
    uint RouteId,
    uint ProgressDm,
    short SpeedCmS,
    sbyte LateralDm,
    byte Flags,
    byte Damage);

/// <summary>Compact 27-byte articulated train delta for up to 24 coupled cars (strictly &lt; 36 B).</summary>
public readonly struct TrainConsistDelta
{
    public uint ActorId32 { get; init; }
    public uint EdgeId { get; init; }
    public uint ProgressDm { get; init; }
    public short SpeedCmS { get; init; }
    public byte Flags { get; init; }
    public byte CarCount { get; init; }
    /// <summary>2 bits per car across up to 24 cars (low 48 bits used).</summary>
    public ulong DamageMask48 { get; init; }
    public ushort CouplerAndBrake { get; init; }
    public short PitchCdeg { get; init; }

    public byte GetCarDamage2Bit(int carIndex) =>
        (uint)carIndex < 24u ? (byte)((DamageMask48 >> (carIndex * 2)) & 0x03UL) : (byte)0;
}

/// <summary>Compact 24-byte maritime vessel / submarine delta (within ADR-0036 20–28 B target).</summary>
public readonly record struct VesselDelta(
    uint ActorId32,
    int EastMeters,
    int NorthMeters,
    ushort CourseCdeg,
    short SpeedCmS,
    ushort DepthDm,
    ushort FloodMask,
    byte Flags,
    sbyte ListTrimByte,
    byte FireByte);

public readonly record struct EntityEventMessage(
    uint Sequence,
    ulong ActorId,
    EntityEventKind Kind,
    uint Param0,
    ushort Param1);

public readonly record struct EntityAckMessage(
    uint HighestAppliedSequence,
    uint Epoch);

/// <summary>
/// Engine-free MTU-safe wire codec for ENet Channel 3 multi-domain AI traffic
/// (types 34..38, &lt;= 1,100 B/packet; ADR-0036 / Spec 0068). Leaves <c>NetProtocol.cs</c>
/// and Channel 1/2 completely untouched.
/// </summary>
public static class EntityNetProtocol
{
    public const byte ProtocolVersion = 1;
    public const int EntityChannel = 3;
    public const int MaxPacketBytes = 1100;

    public const byte TypeEntitySpawnBatch = 34;
    public const byte TypeEntityStateDelta = 35;
    public const byte TypeEntityDespawnBatch = 36;
    public const byte TypeEntityEvent = 37;
    public const byte TypeEntityAck = 38;

    public const int BatchHeaderSize = 8; // type(1)+ver(1)+seq(4)+count(2)
    public const int SpawnEntrySize = 43;
    public const int AirProxyDeltaSize = 18;
    public const int RoadDeltaSize = 18;
    public const int TrainDeltaSize = 27;
    public const int VesselDeltaSize = 24;
    public const int DespawnEntrySize = 4;
    public const int EventPacketSize = 21;
    public const int AckPacketSize = 10;

    public const byte DomainAir = 0;
    public const byte DomainRoad = 1;
    public const byte DomainTrain = 2;
    public const byte DomainSea = 3;

    public static bool IsEntityChannelMessage(byte messageType) =>
        messageType is >= TypeEntitySpawnBatch and <= TypeEntityAck;

    public static int WriteSpawnBatch(
        uint sequence,
        ReadOnlySpan<EntitySpawnEntry> entries,
        Span<byte> dest,
        out int entriesWritten)
    {
        if (dest.Length < BatchHeaderSize)
        {
            entriesWritten = 0;
            return 0;
        }

        int cap = dest.Length < MaxPacketBytes ? dest.Length : MaxPacketBytes;
        int avail = (cap - BatchHeaderSize) / SpawnEntrySize;
        int maxFit = entries.Length < avail ? entries.Length : avail;
        int pos = BatchHeaderSize;
        for (int i = 0; i < maxFit; i++)
        {
            EntitySpawnEntry e = entries[i];
            BinaryPrimitives.WriteUInt64LittleEndian(dest.Slice(pos, 8), e.ActorId);
            BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(pos + 8, 4), e.ActorId32);
            BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(pos + 12, 4), e.ArchetypeId);
            BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(pos + 16, 4), e.RouteId);
            dest[pos + 20] = (byte)e.Domain;
            dest[pos + 21] = (byte)e.Faction;
            dest[pos + 22] = e.Flags;
            BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(pos + 23, 2), e.AliveMask);
            BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(pos + 25, 2), e.DamageSummary);
            BinaryPrimitives.WriteInt32LittleEndian(dest.Slice(pos + 27, 4), e.EastMeters);
            BinaryPrimitives.WriteInt32LittleEndian(dest.Slice(pos + 31, 4), e.NorthMeters);
            BinaryPrimitives.WriteInt32LittleEndian(dest.Slice(pos + 35, 4), e.AltitudeMeters);
            BinaryPrimitives.WriteInt16LittleEndian(dest.Slice(pos + 39, 2), e.HeadingCdeg);
            BinaryPrimitives.WriteInt16LittleEndian(dest.Slice(pos + 41, 2), e.SpeedCmS);
            pos += SpawnEntrySize;
        }

        WriteBatchHeader(dest, TypeEntitySpawnBatch, sequence, (ushort)maxFit);
        entriesWritten = maxFit;
        return pos;
    }

    public static bool TryDecodeSpawnBatch(
        ReadOnlySpan<byte> packet,
        Span<EntitySpawnEntry> entriesOut,
        out uint sequence,
        out int count)
    {
        sequence = 0;
        count = 0;
        if (!TryReadBatchHeader(packet, TypeEntitySpawnBatch, out sequence, out ushort entryCount))
        {
            return false;
        }

        if (packet.Length != BatchHeaderSize + entryCount * SpawnEntrySize || entryCount > entriesOut.Length)
        {
            return false;
        }

        int pos = BatchHeaderSize;
        for (int i = 0; i < entryCount; i++)
        {
            entriesOut[i] = new EntitySpawnEntry(
                ActorId: BinaryPrimitives.ReadUInt64LittleEndian(packet.Slice(pos, 8)),
                ActorId32: BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(pos + 8, 4)),
                ArchetypeId: BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(pos + 12, 4)),
                RouteId: BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(pos + 16, 4)),
                Domain: (TrafficDomain)packet[pos + 20],
                Faction: (TrafficFaction)packet[pos + 21],
                Flags: packet[pos + 22],
                AliveMask: BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(pos + 23, 2)),
                DamageSummary: BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(pos + 25, 2)),
                EastMeters: BinaryPrimitives.ReadInt32LittleEndian(packet.Slice(pos + 27, 4)),
                NorthMeters: BinaryPrimitives.ReadInt32LittleEndian(packet.Slice(pos + 31, 4)),
                AltitudeMeters: BinaryPrimitives.ReadInt32LittleEndian(packet.Slice(pos + 35, 4)),
                HeadingCdeg: BinaryPrimitives.ReadInt16LittleEndian(packet.Slice(pos + 39, 2)),
                SpeedCmS: BinaryPrimitives.ReadInt16LittleEndian(packet.Slice(pos + 41, 2)));
            pos += SpawnEntrySize;
        }

        count = entryCount;
        return true;
    }

    public static void BeginDeltaBatch(uint sequence, Span<byte> dest) =>
        WriteBatchHeader(dest, TypeEntityStateDelta, sequence, 0);

    public static void FinalizeDeltaBatch(Span<byte> dest, ushort count) =>
        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(6, 2), count);

    public static bool TryAppendAirProxyDelta(Span<byte> dest, ref int offset, in AirProxyDelta d)
    {
        int limit = dest.Length < MaxPacketBytes ? dest.Length : MaxPacketBytes;
        if (offset + AirProxyDeltaSize > limit)
        {
            return false;
        }

        dest[offset] = DomainAir;
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(offset + 1, 4), d.ActorId32);
        BinaryPrimitives.WriteInt32LittleEndian(dest.Slice(offset + 5, 4), d.EastMeters);
        BinaryPrimitives.WriteInt32LittleEndian(dest.Slice(offset + 9, 4), d.NorthMeters);
        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(offset + 13, 2), d.AltitudeMeters);
        dest[offset + 15] = d.HeadingByte;
        dest[offset + 16] = d.SpeedByte;
        dest[offset + 17] = d.Flags;
        offset += AirProxyDeltaSize;
        return true;
    }

    public static bool TryAppendRoadDelta(Span<byte> dest, ref int offset, in RoadVehicleDelta d)
    {
        int limit = dest.Length < MaxPacketBytes ? dest.Length : MaxPacketBytes;
        if (offset + RoadDeltaSize > limit)
        {
            return false;
        }

        dest[offset] = DomainRoad;
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(offset + 1, 4), d.ActorId32);
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(offset + 5, 4), d.RouteId);
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(offset + 9, 4), d.ProgressDm);
        BinaryPrimitives.WriteInt16LittleEndian(dest.Slice(offset + 13, 2), d.SpeedCmS);
        dest[offset + 15] = unchecked((byte)d.LateralDm);
        dest[offset + 16] = d.Flags;
        dest[offset + 17] = d.Damage;
        offset += RoadDeltaSize;
        return true;
    }

    public static bool TryAppendTrainDelta(Span<byte> dest, ref int offset, in TrainConsistDelta d)
    {
        int limit = dest.Length < MaxPacketBytes ? dest.Length : MaxPacketBytes;
        if (offset + TrainDeltaSize > limit)
        {
            return false;
        }

        dest[offset] = DomainTrain;
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(offset + 1, 4), d.ActorId32);
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(offset + 5, 4), d.EdgeId);
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(offset + 9, 4), d.ProgressDm);
        BinaryPrimitives.WriteInt16LittleEndian(dest.Slice(offset + 13, 2), d.SpeedCmS);
        dest[offset + 15] = d.Flags;
        dest[offset + 16] = d.CarCount;
        ulong mask = d.DamageMask48;
        for (int b = 0; b < 6; b++)
        {
            dest[offset + 17 + b] = (byte)(mask & 0xFFUL);
            mask >>= 8;
        }

        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(offset + 23, 2), d.CouplerAndBrake);
        BinaryPrimitives.WriteInt16LittleEndian(dest.Slice(offset + 25, 2), d.PitchCdeg);
        offset += TrainDeltaSize;
        return true;
    }

    public static bool TryAppendVesselDelta(Span<byte> dest, ref int offset, in VesselDelta d)
    {
        int limit = dest.Length < MaxPacketBytes ? dest.Length : MaxPacketBytes;
        if (offset + VesselDeltaSize > limit)
        {
            return false;
        }

        dest[offset] = DomainSea;
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(offset + 1, 4), d.ActorId32);
        BinaryPrimitives.WriteInt32LittleEndian(dest.Slice(offset + 5, 4), d.EastMeters);
        BinaryPrimitives.WriteInt32LittleEndian(dest.Slice(offset + 9, 4), d.NorthMeters);
        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(offset + 13, 2), d.CourseCdeg);
        BinaryPrimitives.WriteInt16LittleEndian(dest.Slice(offset + 15, 2), d.SpeedCmS);
        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(offset + 17, 2), d.DepthDm);
        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(offset + 19, 2), d.FloodMask);
        dest[offset + 21] = d.Flags;
        dest[offset + 22] = unchecked((byte)d.ListTrimByte);
        dest[offset + 23] = d.FireByte;
        offset += VesselDeltaSize;
        return true;
    }

    public static bool TryDecodeDeltaEntry(
        ReadOnlySpan<byte> packet,
        ref int offset,
        out byte domain,
        out AirProxyDelta air,
        out RoadVehicleDelta road,
        out TrainConsistDelta train,
        out VesselDelta vessel)
    {
        air = default;
        road = default;
        train = default;
        vessel = default;
        if (offset >= packet.Length)
        {
            domain = 255;
            return false;
        }

        domain = (byte)(packet[offset] & 0x03);
        switch (domain)
        {
            case DomainAir when offset + AirProxyDeltaSize <= packet.Length:
                air = new AirProxyDelta(
                    BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(offset + 1, 4)),
                    BinaryPrimitives.ReadInt32LittleEndian(packet.Slice(offset + 5, 4)),
                    BinaryPrimitives.ReadInt32LittleEndian(packet.Slice(offset + 9, 4)),
                    BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(offset + 13, 2)),
                    packet[offset + 15],
                    packet[offset + 16],
                    packet[offset + 17]);
                offset += AirProxyDeltaSize;
                return true;

            case DomainRoad when offset + RoadDeltaSize <= packet.Length:
                road = new RoadVehicleDelta(
                    BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(offset + 1, 4)),
                    BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(offset + 5, 4)),
                    BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(offset + 9, 4)),
                    BinaryPrimitives.ReadInt16LittleEndian(packet.Slice(offset + 13, 2)),
                    unchecked((sbyte)packet[offset + 15]),
                    packet[offset + 16],
                    packet[offset + 17]);
                offset += RoadDeltaSize;
                return true;

            case DomainTrain when offset + TrainDeltaSize <= packet.Length:
                ulong mask = 0UL;
                for (int b = 5; b >= 0; b--)
                {
                    mask = (mask << 8) | packet[offset + 17 + b];
                }

                train = new TrainConsistDelta
                {
                    ActorId32 = BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(offset + 1, 4)),
                    EdgeId = BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(offset + 5, 4)),
                    ProgressDm = BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(offset + 9, 4)),
                    SpeedCmS = BinaryPrimitives.ReadInt16LittleEndian(packet.Slice(offset + 13, 2)),
                    Flags = packet[offset + 15],
                    CarCount = packet[offset + 16],
                    DamageMask48 = mask,
                    CouplerAndBrake = BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(offset + 23, 2)),
                    PitchCdeg = BinaryPrimitives.ReadInt16LittleEndian(packet.Slice(offset + 25, 2)),
                };
                offset += TrainDeltaSize;
                return true;

            case DomainSea when offset + VesselDeltaSize <= packet.Length:
                vessel = new VesselDelta(
                    BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(offset + 1, 4)),
                    BinaryPrimitives.ReadInt32LittleEndian(packet.Slice(offset + 5, 4)),
                    BinaryPrimitives.ReadInt32LittleEndian(packet.Slice(offset + 9, 4)),
                    BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(offset + 13, 2)),
                    BinaryPrimitives.ReadInt16LittleEndian(packet.Slice(offset + 15, 2)),
                    BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(offset + 17, 2)),
                    BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(offset + 19, 2)),
                    packet[offset + 21],
                    unchecked((sbyte)packet[offset + 22]),
                    packet[offset + 23]);
                offset += VesselDeltaSize;
                return true;

            default:
                return false;
        }
    }

    public static int WriteDespawnBatch(
        uint sequence,
        ReadOnlySpan<uint> actorIds32,
        Span<byte> dest,
        out int entriesWritten)
    {
        if (dest.Length < BatchHeaderSize)
        {
            entriesWritten = 0;
            return 0;
        }

        int cap = dest.Length < MaxPacketBytes ? dest.Length : MaxPacketBytes;
        int avail = (cap - BatchHeaderSize) / DespawnEntrySize;
        int maxFit = actorIds32.Length < avail ? actorIds32.Length : avail;
        int pos = BatchHeaderSize;
        for (int i = 0; i < maxFit; i++)
        {
            BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(pos, 4), actorIds32[i]);
            pos += DespawnEntrySize;
        }

        WriteBatchHeader(dest, TypeEntityDespawnBatch, sequence, (ushort)maxFit);
        entriesWritten = maxFit;
        return pos;
    }

    public static bool TryDecodeDespawnBatch(
        ReadOnlySpan<byte> packet,
        Span<uint> actorIdsOut,
        out uint sequence,
        out int count)
    {
        sequence = 0;
        count = 0;
        if (!TryReadBatchHeader(packet, TypeEntityDespawnBatch, out sequence, out ushort entryCount))
        {
            return false;
        }

        if (packet.Length != BatchHeaderSize + entryCount * DespawnEntrySize || entryCount > actorIdsOut.Length)
        {
            return false;
        }

        int pos = BatchHeaderSize;
        for (int i = 0; i < entryCount; i++)
        {
            actorIdsOut[i] = BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(pos, 4));
            pos += DespawnEntrySize;
        }

        count = entryCount;
        return true;
    }

    public static int WriteEvent(in EntityEventMessage evt, Span<byte> dest)
    {
        if (dest.Length < EventPacketSize)
        {
            return 0;
        }

        dest[0] = TypeEntityEvent;
        dest[1] = ProtocolVersion;
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(2, 4), evt.Sequence);
        BinaryPrimitives.WriteUInt64LittleEndian(dest.Slice(6, 8), evt.ActorId);
        dest[14] = (byte)evt.Kind;
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(15, 4), evt.Param0);
        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(19, 2), evt.Param1);
        return EventPacketSize;
    }

    public static bool TryDecodeEvent(ReadOnlySpan<byte> packet, out EntityEventMessage evt)
    {
        evt = default;
        if (packet.Length != EventPacketSize || packet[0] != TypeEntityEvent || packet[1] != ProtocolVersion)
        {
            return false;
        }

        evt = new EntityEventMessage(
            Sequence: BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(2, 4)),
            ActorId: BinaryPrimitives.ReadUInt64LittleEndian(packet.Slice(6, 8)),
            Kind: (EntityEventKind)packet[14],
            Param0: BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(15, 4)),
            Param1: BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(19, 2)));
        return true;
    }

    public static int WriteAck(in EntityAckMessage ack, Span<byte> dest)
    {
        if (dest.Length < AckPacketSize)
        {
            return 0;
        }

        dest[0] = TypeEntityAck;
        dest[1] = ProtocolVersion;
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(2, 4), ack.HighestAppliedSequence);
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(6, 4), ack.Epoch);
        return AckPacketSize;
    }

    public static bool TryDecodeAck(ReadOnlySpan<byte> packet, out EntityAckMessage ack)
    {
        ack = default;
        if (packet.Length != AckPacketSize || packet[0] != TypeEntityAck || packet[1] != ProtocolVersion)
        {
            return false;
        }

        ack = new EntityAckMessage(
            HighestAppliedSequence: BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(2, 4)),
            Epoch: BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(6, 4)));
        return true;
    }

    public static bool TryReadBatchHeader(
        ReadOnlySpan<byte> packet,
        byte expectedType,
        out uint sequence,
        out ushort count)
    {
        sequence = 0;
        count = 0;
        if (packet.Length < BatchHeaderSize || packet.Length > MaxPacketBytes
            || packet[0] != expectedType || packet[1] != ProtocolVersion)
        {
            return false;
        }

        sequence = BinaryPrimitives.ReadUInt32LittleEndian(packet.Slice(2, 4));
        count = BinaryPrimitives.ReadUInt16LittleEndian(packet.Slice(6, 2));
        return true;
    }

    private static void WriteBatchHeader(Span<byte> dest, byte messageType, uint sequence, ushort count)
    {
        dest[0] = messageType;
        dest[1] = ProtocolVersion;
        BinaryPrimitives.WriteUInt32LittleEndian(dest.Slice(2, 4), sequence);
        BinaryPrimitives.WriteUInt16LittleEndian(dest.Slice(6, 2), count);
    }
}
