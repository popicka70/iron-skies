using System;
using System.Buffers.Binary;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Net;

/// <summary>Compact decoded state snapshot for one AAA site inside <see cref="AaaNetProtocol.TypeAaaSiteState"/>.</summary>
public readonly record struct AaaSiteNetEntry(
    ushort SiteId,
    ushort Revision,
    byte UnitCount,
    ulong PackedStatesLow,
    ulong PackedStatesHigh);

/// <summary>Decoded Channel 3 fire/burst/lock event (exact 18-byte wire format).</summary>
public readonly record struct AaaFireNetEvent(
    ushort SiteId,
    byte UnitIndex,
    AaaFireEventKind Kind,
    bool IsEcef,
    byte RadiusCode,
    byte Seed,
    Vec3 Position);

/// <summary>
/// Standalone wire encoder/decoder for <see cref="TypeAaaSiteState"/> (32, Channel 2, &lt;= 1,100 B)
/// and <see cref="TypeAaaFireEvent"/> (33, Channel 3, &lt;= 18 B), keeping <c>NetProtocol.cs</c> and
/// <c>DestructionNetProtocol.cs</c> untouched at their line-size baselines (ADR-0035).
/// Zero <c>float</c> fields and zero heap allocations in span APIs.
/// </summary>
public static class AaaNetProtocol
{
    public const byte TypeAaaSiteState = 32;
    public const byte TypeAaaFireEvent = 33;
    public const byte ProtocolVersion = 1;
    public const int SiteStateHeaderSize = 10;
    public const int MaxSiteStatePacketSize = 1100;
    public const int FireEventPacketSize = 18;
    public const int MaxUnitsPerSiteEntry = 64;

    private const byte VersionMask = 0x0F;
    private const byte FlagAck = 0x10;
    private const byte FlagIsEcef = 0x20;
    private const byte FireKindMask = 0x03;
    private const byte FireFlagEcef = 0x04;
    private const double QuarterMeterScale = 4.0;
    private const double InvQuarterMeterScale = 0.25;

    /// <summary>
    /// Packs up to 64 <see cref="AaaUnitState"/> values into two <c>ulong</c> words (2 bits/unit).
    /// </summary>
    public static void PackUnitStates(
        ReadOnlySpan<AaaUnitState> states,
        out byte unitCount,
        out ulong packedLow,
        out ulong packedHigh)
    {
        int n = states.Length < MaxUnitsPerSiteEntry ? states.Length : MaxUnitsPerSiteEntry;
        unitCount = (byte)n;
        packedLow = 0UL;
        packedHigh = 0UL;
        for (int i = 0; i < n; i++)
        {
            ulong bits = ((ulong)states[i]) & 0x03UL;
            if (i < 32)
            {
                packedLow |= bits << (i * 2);
            }
            else
            {
                packedHigh |= bits << ((i - 32) * 2);
            }
        }
    }

    public static AaaUnitState UnpackUnitState(in AaaSiteNetEntry entry, int unitIndex)
    {
        if ((uint)unitIndex >= entry.UnitCount)
        {
            return AaaUnitState.Intact;
        }

        ulong bits = unitIndex < 32
            ? (entry.PackedStatesLow >> (unitIndex * 2)) & 0x03UL
            : (entry.PackedStatesHigh >> ((unitIndex - 32) * 2)) & 0x03UL;
        return (AaaUnitState)bits;
    }

    /// <summary>Encodes as many AAA site entries as fit inside <see cref="MaxSiteStatePacketSize"/> (1,100 B).</summary>
    public static int EncodeSiteStates(
        uint serverTick,
        ushort batchRevision,
        bool isEcef,
        ReadOnlySpan<AaaSiteNetEntry> entries,
        Span<byte> destination,
        out int sitesWritten)
    {
        int limit = destination.Length < MaxSiteStatePacketSize ? destination.Length : MaxSiteStatePacketSize;
        if (limit < SiteStateHeaderSize)
        {
            throw new ArgumentException($"Destination must be at least {SiteStateHeaderSize} bytes.", nameof(destination));
        }

        int offset = SiteStateHeaderSize;
        sitesWritten = 0;
        for (int i = 0; i < entries.Length; i++)
        {
            ref readonly AaaSiteNetEntry e = ref entries[i];
            int count = e.UnitCount <= MaxUnitsPerSiteEntry ? e.UnitCount : MaxUnitsPerSiteEntry;
            int stateBytes = (count + 3) >> 2;
            int entrySize = 5 + stateBytes;
            if (offset + entrySize > limit)
            {
                break;
            }

            BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(offset), e.SiteId);
            BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(offset + 2), e.Revision);
            destination[offset + 4] = (byte)count;
            offset += 5;

            for (int b = 0; b < stateBytes; b++)
            {
                int byteShift = (b & 7) * 8;
                ulong word = b < 8 ? e.PackedStatesLow : e.PackedStatesHigh;
                destination[offset++] = (byte)((word >> byteShift) & 0xFFUL);
            }

            sitesWritten++;
        }

        destination[0] = TypeAaaSiteState;
        destination[1] = (byte)(ProtocolVersion | (isEcef ? FlagIsEcef : 0));
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(2), serverTick);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(6), batchRevision);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(8), (ushort)sitesWritten);
        return offset;
    }

    public static int EncodeSiteStateAck(uint serverTick, ushort ackRevision, Span<byte> destination)
    {
        if (destination.Length < SiteStateHeaderSize)
        {
            throw new ArgumentException($"Destination must be at least {SiteStateHeaderSize} bytes.", nameof(destination));
        }

        destination[0] = TypeAaaSiteState;
        destination[1] = (byte)(ProtocolVersion | FlagAck);
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(2), serverTick);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(6), ackRevision);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(8), 0);
        return SiteStateHeaderSize;
    }

    public static bool TryDecodeSiteStates(
        ReadOnlySpan<byte> source,
        Span<AaaSiteNetEntry> entriesOut,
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

        if (source.Length < SiteStateHeaderSize || source.Length > MaxSiteStatePacketSize)
        {
            return false;
        }
        if (source[0] != TypeAaaSiteState || (source[1] & VersionMask) != ProtocolVersion)
        {
            return false;
        }

        isAck = (source[1] & FlagAck) != 0;
        isEcef = (source[1] & FlagIsEcef) != 0;
        serverTick = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(2));
        batchRevision = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(6));
        ushort declared = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(8));

        if (isAck)
        {
            return declared == 0 && source.Length == SiteStateHeaderSize;
        }

        if (declared > entriesOut.Length)
        {
            return false;
        }

        int offset = SiteStateHeaderSize;
        for (int i = 0; i < declared; i++)
        {
            if (offset + 5 > source.Length)
            {
                return false;
            }

            ushort siteId = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(offset));
            ushort rev = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(offset + 2));
            byte unitCount = source[offset + 4];
            offset += 5;
            if (unitCount > MaxUnitsPerSiteEntry)
            {
                return false;
            }

            int stateBytes = (unitCount + 3) >> 2;
            if (offset + stateBytes > source.Length)
            {
                return false;
            }

            ulong low = 0UL;
            ulong high = 0UL;
            for (int b = 0; b < stateBytes; b++)
            {
                ulong val = source[offset++];
                int shift = (b & 7) * 8;
                if (b < 8)
                {
                    low |= val << shift;
                }
                else
                {
                    high |= val << shift;
                }
            }

            entriesOut[i] = new AaaSiteNetEntry(siteId, rev, unitCount, low, high);
        }

        if (offset != source.Length)
        {
            return false;
        }

        entryCount = declared;
        return true;
    }

    /// <summary>Encodes one Channel 3 fire/burst/lock event in exact 18 bytes (0.25 m resolution).</summary>
    public static int EncodeFireEvent(in AaaFireNetEvent evt, Span<byte> destination)
    {
        if (destination.Length < FireEventPacketSize)
        {
            throw new ArgumentException($"Destination must be at least {FireEventPacketSize} bytes.", nameof(destination));
        }

        byte flags = (byte)(((int)evt.Kind & FireKindMask)
            | (evt.IsEcef ? FireFlagEcef : 0)
            | (((int)evt.RadiusCode & 0x0F) << 4));

        destination[0] = TypeAaaFireEvent;
        destination[1] = flags;
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(2), evt.SiteId);
        destination[4] = evt.UnitIndex;
        destination[5] = evt.Seed;
        BinaryPrimitives.WriteInt32LittleEndian(destination.Slice(6), QuantizeQuarterMeter(evt.Position.X));
        BinaryPrimitives.WriteInt32LittleEndian(destination.Slice(10), QuantizeQuarterMeter(evt.Position.Y));
        BinaryPrimitives.WriteInt32LittleEndian(destination.Slice(14), QuantizeQuarterMeter(evt.Position.Z));
        return FireEventPacketSize;
    }

    public static bool TryDecodeFireEvent(ReadOnlySpan<byte> source, out AaaFireNetEvent evt)
    {
        evt = default;
        if (source.Length != FireEventPacketSize || source[0] != TypeAaaFireEvent)
        {
            return false;
        }

        byte flags = source[1];
        var kind = (AaaFireEventKind)(flags & FireKindMask);
        bool isEcef = (flags & FireFlagEcef) != 0;
        byte radiusCode = (byte)((flags >> 4) & 0x0F);
        ushort siteId = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(2));
        byte unitIdx = source[4];
        byte seed = source[5];
        double x = BinaryPrimitives.ReadInt32LittleEndian(source.Slice(6)) * InvQuarterMeterScale;
        double y = BinaryPrimitives.ReadInt32LittleEndian(source.Slice(10)) * InvQuarterMeterScale;
        double z = BinaryPrimitives.ReadInt32LittleEndian(source.Slice(14)) * InvQuarterMeterScale;

        evt = new AaaFireNetEvent(siteId, unitIdx, kind, isEcef, radiusCode, seed, new Vec3(x, y, z));
        return true;
    }

    private static int QuantizeQuarterMeter(double meters)
    {
        if (!double.IsFinite(meters))
        {
            return 0;
        }

        double q = meters * QuarterMeterScale;
        double rounded = q >= 0.0 ? DeterministicMath.Floor(q + 0.5) : -DeterministicMath.Floor(-q + 0.5);
        double clamped = DeterministicMath.Clamp(rounded, -2_000_000_000.0, 2_000_000_000.0);
        return (int)clamped;
    }
}
