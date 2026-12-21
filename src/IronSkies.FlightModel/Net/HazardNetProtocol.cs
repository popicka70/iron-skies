using System;
using System.Buffers.Binary;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>Sparse dirty state snapshot for one strategic facility component (Channel 2).</summary>
public readonly record struct StrategicComponentNetEntry(
    uint FacilityId,
    ushort ComponentIndex,
    StrategicComponentStage Stage,
    byte IntegrityQ,
    byte HeatQ,
    byte Flags,
    ushort FireTimerSec);

/// <summary>Wire payload for <see cref="HazardNetProtocol.TypeStrategicCascadeEvent"/> (exact 48 B).</summary>
public readonly record struct StrategicCascadeNetEvent(
    uint FacilityId,
    ushort ComponentIndex,
    StrategicCascadeKind Kind,
    bool IsEcef,
    bool IsPrimary,
    bool TriggersBleve,
    uint Seed,
    double EquivalentTntKg,
    Vec3 Position,
    double DurationSec);

/// <summary>
/// Standalone wire encoder/decoder for <see cref="TypeStrategicState"/> (39, Channel 2, &lt;= 1,100 B)
/// and <see cref="TypeStrategicCascadeEvent"/> (40, Channel 2, &lt;= 48 B), keeping
/// <c>NetProtocol.cs</c> and <c>DestructionNetProtocol.cs</c> untouched (ADR-0037).
/// Strictly uses <see cref="double"/> and integer encodings with zero heap allocations.
/// </summary>
public static class HazardNetProtocol
{
    public const byte TypeStrategicState = 39;
    public const byte TypeStrategicCascadeEvent = 40;
    public const byte ProtocolVersion = 1;
    public const int StateHeaderSize = 12;
    public const int StateEntrySize = 12;
    public const int MaxStatePacketSize = 1100;
    public const int MaxStateEntriesPerPacket = (MaxStatePacketSize - StateHeaderSize) / StateEntrySize;
    public const int CascadeEventPacketSize = 48;

    public const byte CompFlagOnFire = 1 << 0;
    public const byte CompFlagBlevePending = 1 << 1;
    public const byte CompFlagPlumeActive = 1 << 2;

    private const byte VersionMask = 0x0F;
    private const byte HeaderFlagAck = 0x10;
    private const byte HeaderFlagEcef = 0x20;
    private const byte CascadeFlagEcef = 1 << 0;
    private const byte CascadeFlagPrimary = 1 << 1;
    private const byte CascadeFlagBleve = 1 << 2;

    public static byte QuantizeUnit01(double value)
    {
        if (!double.IsFinite(value) || value <= 0.0)
        {
            return 0;
        }

        if (value >= 1.0)
        {
            return 255;
        }

        return (byte)DeterministicMath.Floor(value * 255.0 + 0.5);
    }

    public static double DequantizeUnit01(byte q) => q * (1.0 / 255.0);

    public static int EncodeStrategicState(
        uint serverTick,
        ushort batchRevision,
        bool isEcef,
        ReadOnlySpan<StrategicComponentNetEntry> entries,
        Span<byte> destination,
        out int entriesWritten)
    {
        int limit = destination.Length < MaxStatePacketSize ? destination.Length : MaxStatePacketSize;
        if (limit < StateHeaderSize)
        {
            throw new ArgumentException($"Destination must be at least {StateHeaderSize} bytes.", nameof(destination));
        }

        int maxFit = (limit - StateHeaderSize) / StateEntrySize;
        entriesWritten = entries.Length < maxFit ? entries.Length : maxFit;
        int offset = StateHeaderSize;

        for (int i = 0; i < entriesWritten; i++)
        {
            ref readonly StrategicComponentNetEntry e = ref entries[i];
            BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(offset), e.FacilityId);
            BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(offset + 4), e.ComponentIndex);
            destination[offset + 6] = (byte)e.Stage;
            destination[offset + 7] = e.IntegrityQ;
            destination[offset + 8] = e.HeatQ;
            destination[offset + 9] = e.Flags;
            BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(offset + 10), e.FireTimerSec);
            offset += StateEntrySize;
        }

        destination[0] = TypeStrategicState;
        destination[1] = (byte)(ProtocolVersion | (isEcef ? HeaderFlagEcef : 0));
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(2), serverTick);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(6), batchRevision);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(8), (ushort)entriesWritten);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(10), 0);
        return offset;
    }

    public static int EncodeStrategicStateAck(uint serverTick, ushort ackRevision, Span<byte> destination)
    {
        if (destination.Length < StateHeaderSize)
        {
            throw new ArgumentException($"Destination must be at least {StateHeaderSize} bytes.", nameof(destination));
        }

        destination[0] = TypeStrategicState;
        destination[1] = (byte)(ProtocolVersion | HeaderFlagAck);
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(2), serverTick);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(6), ackRevision);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(8), 0);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(10), 0);
        return StateHeaderSize;
    }

    public static bool TryDecodeStrategicState(
        ReadOnlySpan<byte> source,
        Span<StrategicComponentNetEntry> entriesOut,
        out uint serverTick,
        out ushort batchRevision,
        out bool isAck,
        out bool isEcef,
        out int entryCount)
    {
        serverTick = 0;
        batchRevision = 0;
        isAck = false;
        isEcef = false;
        entryCount = 0;

        if (source.Length < StateHeaderSize || source.Length > MaxStatePacketSize)
        {
            return false;
        }
        if (source[0] != TypeStrategicState || (source[1] & VersionMask) != ProtocolVersion)
        {
            return false;
        }

        isAck = (source[1] & HeaderFlagAck) != 0;
        isEcef = (source[1] & HeaderFlagEcef) != 0;
        serverTick = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(2));
        batchRevision = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(6));
        ushort declared = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(8));

        if (isAck)
        {
            return declared == 0 && source.Length == StateHeaderSize;
        }

        if (declared > entriesOut.Length || StateHeaderSize + declared * StateEntrySize != source.Length)
        {
            return false;
        }

        int offset = StateHeaderSize;
        for (int i = 0; i < declared; i++)
        {
            uint facId = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(offset));
            ushort compIdx = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(offset + 4));
            byte stageRaw = source[offset + 6];
            if (stageRaw > (byte)StrategicComponentStage.CatastrophicDestroyed)
            {
                return false;
            }

            entriesOut[i] = new StrategicComponentNetEntry(
                facId,
                compIdx,
                (StrategicComponentStage)stageRaw,
                source[offset + 7],
                source[offset + 8],
                source[offset + 9],
                BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(offset + 10)));
            offset += StateEntrySize;
        }

        entryCount = declared;
        return true;
    }

    /// <summary>Encodes one strategic cascade/BLEVE/cook-off event in exact 48 bytes.</summary>
    public static int EncodeCascadeEvent(in StrategicCascadeNetEvent evt, Span<byte> destination)
    {
        if (destination.Length < CascadeEventPacketSize)
        {
            throw new ArgumentException($"Destination must be at least {CascadeEventPacketSize} bytes.", nameof(destination));
        }

        byte frameFlags = 0;
        if (evt.IsEcef) frameFlags |= CascadeFlagEcef;
        if (evt.IsPrimary) frameFlags |= CascadeFlagPrimary;
        if (evt.TriggersBleve) frameFlags |= CascadeFlagBleve;

        destination[0] = TypeStrategicCascadeEvent;
        destination[1] = ProtocolVersion;
        destination[2] = frameFlags;
        destination[3] = (byte)evt.Kind;
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(4), evt.FacilityId);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(8), evt.ComponentIndex);
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(10), evt.Seed);
        BinaryPrimitives.WriteDoubleLittleEndian(destination.Slice(14), evt.EquivalentTntKg);
        BinaryPrimitives.WriteDoubleLittleEndian(destination.Slice(22), evt.Position.X);
        BinaryPrimitives.WriteDoubleLittleEndian(destination.Slice(30), evt.Position.Y);
        BinaryPrimitives.WriteDoubleLittleEndian(destination.Slice(38), evt.Position.Z);

        double ds = double.IsFinite(evt.DurationSec) && evt.DurationSec > 0.0
            ? DeterministicMath.Clamp(evt.DurationSec * 10.0, 0.0, 65535.0)
            : 0.0;
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(46), (ushort)DeterministicMath.Floor(ds + 0.5));
        return CascadeEventPacketSize;
    }

    public static bool TryDecodeCascadeEvent(ReadOnlySpan<byte> source, out StrategicCascadeNetEvent evt)
    {
        evt = default;
        if (source.Length != CascadeEventPacketSize
            || source[0] != TypeStrategicCascadeEvent
            || source[1] != ProtocolVersion)
        {
            return false;
        }

        byte frameFlags = source[2];
        byte kindRaw = source[3];
        if (kindRaw > (byte)StrategicCascadeKind.SteamRupture)
        {
            return false;
        }

        evt = new StrategicCascadeNetEvent(
            FacilityId: BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(4)),
            ComponentIndex: BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(8)),
            Kind: (StrategicCascadeKind)kindRaw,
            IsEcef: (frameFlags & CascadeFlagEcef) != 0,
            IsPrimary: (frameFlags & CascadeFlagPrimary) != 0,
            TriggersBleve: (frameFlags & CascadeFlagBleve) != 0,
            Seed: BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(10)),
            EquivalentTntKg: BinaryPrimitives.ReadDoubleLittleEndian(source.Slice(14)),
            Position: new Vec3(
                BinaryPrimitives.ReadDoubleLittleEndian(source.Slice(22)),
                BinaryPrimitives.ReadDoubleLittleEndian(source.Slice(30)),
                BinaryPrimitives.ReadDoubleLittleEndian(source.Slice(38))),
            DurationSec: BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(46)) * 0.1);
        return true;
    }
}
