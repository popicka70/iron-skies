using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Allocation-free IEEE 802.3 CRC-32 used for delta-journal frame integrity.
/// </summary>
public static class Crc32
{
    private static readonly uint[] Table = BuildTable();

    private static uint[] BuildTable()
    {
        var table = new uint[256];
        const uint poly = 0xEDB88320u;
        for (uint i = 0; i < 256; i++)
        {
            uint crc = i;
            for (int bit = 0; bit < 8; bit++)
            {
                crc = (crc & 1u) != 0 ? (crc >> 1) ^ poly : (crc >> 1);
            }

            table[i] = crc;
        }

        return table;
    }

    public static uint Compute(ReadOnlySpan<byte> data)
    {
        uint crc = 0xFFFFFFFFu;
        for (int i = 0; i < data.Length; i++)
        {
            crc = Table[(crc ^ data[i]) & 0xFFu] ^ (crc >> 8);
        }

        return crc ^ 0xFFFFFFFFu;
    }
}

/// <summary>Player-placed or session-scoped world item / map annotation (M4 persistence).</summary>
public sealed class PlacedWorldItem : IEquatable<PlacedWorldItem>
{
    public ulong ItemId { get; init; }
    public string Kind { get; init; } = "";
    public string Label { get; init; } = "";
    public double EastM { get; init; }
    public double NorthM { get; init; }
    public double AltitudeM { get; init; }
    public double YawDeg { get; init; }
    public byte OwnerId { get; init; }
    public uint CreatedTick { get; init; }
    public uint Flags { get; init; }

    public bool Equals(PlacedWorldItem? other)
    {
        if (other is null) return false;
        return ItemId == other.ItemId
            && string.Equals(Kind, other.Kind, StringComparison.Ordinal)
            && string.Equals(Label, other.Label, StringComparison.Ordinal)
            && BitConverter.DoubleToInt64Bits(EastM) == BitConverter.DoubleToInt64Bits(other.EastM)
            && BitConverter.DoubleToInt64Bits(NorthM) == BitConverter.DoubleToInt64Bits(other.NorthM)
            && BitConverter.DoubleToInt64Bits(AltitudeM) == BitConverter.DoubleToInt64Bits(other.AltitudeM)
            && BitConverter.DoubleToInt64Bits(YawDeg) == BitConverter.DoubleToInt64Bits(other.YawDeg)
            && OwnerId == other.OwnerId
            && CreatedTick == other.CreatedTick
            && Flags == other.Flags;
    }

    public override bool Equals(object? obj) => Equals(obj as PlacedWorldItem);

    public override int GetHashCode() => ItemId.GetHashCode();
}

/// <summary>Persistent sortie/supply state for one airfield in the active session.</summary>
public sealed class AirfieldSessionState : IEquatable<AirfieldSessionState>
{
    public string AirfieldId { get; init; } = "";
    public double FuelStockKg { get; init; }
    public double MunitionsStockKg { get; init; }
    public int ReadinessPercent { get; init; } = 100;
    public uint ActiveSorties { get; init; }
    public uint CompletedSorties { get; init; }

    public bool Equals(AirfieldSessionState? other)
    {
        if (other is null) return false;
        return string.Equals(AirfieldId, other.AirfieldId, StringComparison.Ordinal)
            && BitConverter.DoubleToInt64Bits(FuelStockKg) == BitConverter.DoubleToInt64Bits(other.FuelStockKg)
            && BitConverter.DoubleToInt64Bits(MunitionsStockKg) == BitConverter.DoubleToInt64Bits(other.MunitionsStockKg)
            && ReadinessPercent == other.ReadinessPercent
            && ActiveSorties == other.ActiveSorties
            && CompletedSorties == other.CompletedSorties;
    }

    public override bool Equals(object? obj) => Equals(obj as AirfieldSessionState);

    public override int GetHashCode() => StringComparer.Ordinal.GetHashCode(AirfieldId);
}

public enum SortieStatus : byte
{
    Active = 0,
    Landed = 1,
    Lost = 2,
    Aborted = 3,
}

/// <summary>Persistent record for one player or AI sortie within a session.</summary>
public sealed class SortieRecord : IEquatable<SortieRecord>
{
    public ulong SortieId { get; init; }
    public byte PlayerId { get; init; }
    public string Callsign { get; init; } = "";
    public string AircraftId { get; init; } = "";
    public string AirfieldId { get; init; } = "";
    public uint StartTick { get; init; }
    public uint EndTick { get; init; }
    public SortieStatus Status { get; init; }

    public bool Equals(SortieRecord? other)
    {
        if (other is null) return false;
        return SortieId == other.SortieId
            && PlayerId == other.PlayerId
            && string.Equals(Callsign, other.Callsign, StringComparison.Ordinal)
            && string.Equals(AircraftId, other.AircraftId, StringComparison.Ordinal)
            && string.Equals(AirfieldId, other.AirfieldId, StringComparison.Ordinal)
            && StartTick == other.StartTick
            && EndTick == other.EndTick
            && Status == other.Status;
    }

    public override bool Equals(object? obj) => Equals(obj as SortieRecord);

    public override int GetHashCode() => SortieId.GetHashCode();
}

/// <summary>Persisted session header stored in <c>manifest.json</c>.</summary>
public sealed class SessionWorldMetadata
{
    public const int CurrentFormatVersion = 1;

    public int FormatVersion { get; set; } = CurrentFormatVersion;
    public string SessionId { get; set; } = "default";
    public string TheatreId { get; set; } = "normandy-1944";
    public bool HasTimeOfDay { get; set; }
    public double UtcHours { get; set; } = 12.0;
    public int DayOfYear { get; set; } = CelestialEphemeris.DefaultSolsticeDayOfYear;
    public string WeatherPresetId { get; set; } = "calm";
    public ulong WeatherSeed { get; set; } = IronSkies.FlightModel.Atmosphere.WeatherSeed.DefaultSessionSeed;
    public string WeatherBlobSha256 { get; set; } = "";
    public string DestructionSnapshotSha256 { get; set; } = "";
    public string ItemsSnapshotSha256 { get; set; } = "";
    public ulong JournalAppliedSeq { get; set; }
    public ulong JournalLatestSeq { get; set; }
    public string UpdatedUtcIso { get; set; } = "";

    public static double SanitizeUtcHours(double utcHours)
    {
        if (!double.IsFinite(utcHours))
        {
            return 12.0;
        }

        double wrapped = utcHours - 24.0 * DeterministicMath.Floor(utcHours / 24.0);
        return wrapped >= 24.0 ? 0.0 : wrapped;
    }

    public static int SanitizeDayOfYear(int dayOfYear)
    {
        int zeroBased = dayOfYear - 1;
        int mod = zeroBased % 365;
        if (mod < 0)
        {
            mod += 365;
        }

        return mod + 1;
    }

    public static (double UtcHours, int DayOfYear) AdvanceCelestialTime(
        double startUtcHours,
        int startDayOfYear,
        double elapsedSeconds)
    {
        if (!double.IsFinite(elapsedSeconds) || elapsedSeconds <= 0.0)
        {
            return (SanitizeUtcHours(startUtcHours), SanitizeDayOfYear(startDayOfYear));
        }

        double totalHours = SanitizeUtcHours(startUtcHours) + elapsedSeconds / 3600.0;
        int wholeDays = (int)DeterministicMath.Floor(totalHours / 24.0);
        double wrappedHours = totalHours - 24.0 * wholeDays;
        if (wrappedHours >= 24.0)
        {
            wrappedHours = 0.0;
            wholeDays++;
        }

        return (wrappedHours, SanitizeDayOfYear(startDayOfYear + wholeDays));
    }
}

/// <summary>Complete in-memory session world state reconstructed from CAS + delta journal.</summary>
public sealed class SessionWorldSnapshot
{
    private const ulong FnvOffsetBasis = 1469598103934665603UL;
    private const ulong FnvPrime = 1099511628211UL;

    public SessionWorldSnapshot(
        SessionWorldMetadata? metadata = null,
        WorldDestructionState? destruction = null)
    {
        Metadata = metadata ?? new SessionWorldMetadata();
        Destruction = destruction ?? new WorldDestructionState();
    }

    public SessionWorldMetadata Metadata { get; }
    public WorldDestructionState Destruction { get; }
    public WeatherPreset? RestoredWeatherPreset { get; set; }
    public SortedDictionary<ulong, PlacedWorldItem> PlacedItems { get; } = new();
    public SortedDictionary<string, AirfieldSessionState> Airfields { get; } = new(StringComparer.Ordinal);
    public SortedDictionary<ulong, SortieRecord> Sorties { get; } = new();

    /// <summary>
    /// Deterministic 64-bit FNV-1a hash of the full session state (metadata, weather/time,
    /// destruction state, placed items, airfield states, and sorties).
    /// </summary>
    public ulong ComputeStateHash()
    {
        ulong hash = FnvOffsetBasis;
        hash = MixString(hash, Metadata.SessionId);
        hash = MixString(hash, Metadata.TheatreId);
        hash = MixU32(hash, Metadata.HasTimeOfDay ? 1u : 0u);
        if (Metadata.HasTimeOfDay)
        {
            hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(Metadata.UtcHours));
        }

        hash = MixU32(hash, (uint)Metadata.DayOfYear);
        hash = MixString(hash, Metadata.WeatherPresetId);
        hash = MixU64(hash, Metadata.WeatherSeed);
        hash = MixU64(hash, Destruction.StateHash());

        hash = MixU32(hash, (uint)PlacedItems.Count);
        foreach (PlacedWorldItem item in PlacedItems.Values)
        {
            hash = MixU64(hash, item.ItemId);
            hash = MixString(hash, item.Kind);
            hash = MixString(hash, item.Label);
            hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(item.EastM));
            hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(item.NorthM));
            hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(item.AltitudeM));
            hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(item.YawDeg));
            hash = MixU32(hash, item.OwnerId);
            hash = MixU32(hash, item.CreatedTick);
            hash = MixU32(hash, item.Flags);
        }

        hash = MixU32(hash, (uint)Airfields.Count);
        foreach (AirfieldSessionState af in Airfields.Values)
        {
            hash = MixString(hash, af.AirfieldId);
            hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(af.FuelStockKg));
            hash = MixU64(hash, (ulong)BitConverter.DoubleToInt64Bits(af.MunitionsStockKg));
            hash = MixU32(hash, (uint)af.ReadinessPercent);
            hash = MixU32(hash, af.ActiveSorties);
            hash = MixU32(hash, af.CompletedSorties);
        }

        hash = MixU32(hash, (uint)Sorties.Count);
        foreach (SortieRecord s in Sorties.Values)
        {
            hash = MixU64(hash, s.SortieId);
            hash = MixU32(hash, s.PlayerId);
            hash = MixString(hash, s.Callsign);
            hash = MixString(hash, s.AircraftId);
            hash = MixString(hash, s.AirfieldId);
            hash = MixU32(hash, s.StartTick);
            hash = MixU32(hash, s.EndTick);
            hash = MixU32(hash, (uint)s.Status);
        }

        return hash;
    }

    private static ulong MixU32(ulong hash, uint value)
    {
        hash ^= value;
        return hash * FnvPrime;
    }

    private static ulong MixU64(ulong hash, ulong value)
    {
        hash ^= value;
        return hash * FnvPrime;
    }

    private static ulong MixString(ulong hash, string? text)
    {
        if (string.IsNullOrEmpty(text))
        {
            return MixU32(hash, 0u);
        }

        hash = MixU32(hash, (uint)text.Length);
        for (int i = 0; i < text.Length; i++)
        {
            hash = MixU32(hash, text[i]);
        }

        return hash;
    }
}

public enum DeltaRecordKind : byte
{
    BuildingDamage = 1,
    RazedSector = 2,
    LandmarkDamage = 3,
    WeatherAndTime = 4,
    PlacedItemUpsert = 5,
    PlacedItemRemove = 6,
    AirfieldStateUpsert = 7,
    SortieUpsert = 8,
    CheckpointMarker = 9,
}

public readonly struct ParsedDeltaFrame
{
    public ulong Seq { get; init; }
    public uint Tick { get; init; }
    public DeltaRecordKind Kind { get; init; }
    public byte[] Payload { get; init; }
}

/// <summary>
/// Deterministic binary framing and payload encoder/decoder for <see cref="DeltaJournal"/>.
/// The hot-path <c>TryFormat*</c> methods operate exclusively on <see cref="Span{T}"/> with
/// zero heap allocations.
/// </summary>
public static class DeltaJournalCodec
{
    public static ReadOnlySpan<byte> FileMagic => "ISDJ"u8;
    public const int FileHeaderSize = 16;
    public const ushort FormatVersion = 1;

    public const uint FrameMagic = 0x314A4449u; // "IDJ1" LE
    public const int FrameHeaderSize = 21;      // Magic(4) + Seq(8) + Tick(4) + Kind(1) + Len(4)
    public const int FrameTrailerSize = 4;      // Crc32(4)
    public const int FrameOverhead = FrameHeaderSize + FrameTrailerSize;
    public const int MaxPayloadBytes = 1024 * 1024;

    public const int BuildingDamagePayloadSize = 30;
    public const int RazedSectorPayloadSize = 44;
    public const int LandmarkDamagePayloadSize = 21;
    public const int PlacedItemRemovePayloadSize = 8;

    public static void WriteFileHeader(Span<byte> dest)
    {
        if (dest.Length < FileHeaderSize)
        {
            throw new ArgumentException($"Destination must be at least {FileHeaderSize} bytes.", nameof(dest));
        }

        FileMagic.CopyTo(dest);
        BinaryPrimitives.WriteUInt16LittleEndian(dest[4..], FormatVersion);
        BinaryPrimitives.WriteUInt16LittleEndian(dest[6..], 0);
        BinaryPrimitives.WriteUInt64LittleEndian(dest[8..], 0UL);
    }

    public static bool TryValidateFileHeader(ReadOnlySpan<byte> src)
    {
        if (src.Length < FileHeaderSize)
        {
            return false;
        }

        if (!src[..4].SequenceEqual(FileMagic))
        {
            return false;
        }

        ushort version = BinaryPrimitives.ReadUInt16LittleEndian(src[4..]);
        return version == FormatVersion;
    }

    /// <summary>
    /// Formats a CRC32-protected journal frame directly into <paramref name="destination"/>
    /// with zero managed heap allocations.
    /// </summary>
    public static bool TryFormatFrame(
        Span<byte> destination,
        ulong seq,
        uint tick,
        DeltaRecordKind kind,
        ReadOnlySpan<byte> payload,
        out int bytesWritten)
    {
        int totalSize = FrameOverhead + payload.Length;
        if (payload.Length > MaxPayloadBytes || destination.Length < totalSize)
        {
            bytesWritten = 0;
            return false;
        }

        BinaryPrimitives.WriteUInt32LittleEndian(destination, FrameMagic);
        BinaryPrimitives.WriteUInt64LittleEndian(destination[4..], seq);
        BinaryPrimitives.WriteUInt32LittleEndian(destination[12..], tick);
        destination[16] = (byte)kind;
        BinaryPrimitives.WriteInt32LittleEndian(destination[17..], payload.Length);
        if (!payload.IsEmpty)
        {
            payload.CopyTo(destination[FrameHeaderSize..]);
        }

        int crcEnd = FrameHeaderSize + payload.Length;
        uint crc = Crc32.Compute(destination.Slice(4, crcEnd - 4));
        BinaryPrimitives.WriteUInt32LittleEndian(destination[crcEnd..], crc);
        bytesWritten = totalSize;
        return true;
    }

    /// <summary>Zero-allocation formatter for a <see cref="DeltaRecordKind.BuildingDamage"/> frame.</summary>
    public static bool TryFormatBuildingDamageFrame(
        Span<byte> destination,
        ulong seq,
        uint tick,
        int cellX,
        int cellY,
        ulong canonicalId,
        ushort hp,
        ushort maxHp,
        byte flagsRaw,
        byte subSector,
        uint revision,
        uint fireStartTick,
        out int bytesWritten)
    {
        Span<byte> payload = stackalloc byte[BuildingDamagePayloadSize];
        BinaryPrimitives.WriteInt32LittleEndian(payload[0..], cellX);
        BinaryPrimitives.WriteInt32LittleEndian(payload[4..], cellY);
        BinaryPrimitives.WriteUInt64LittleEndian(payload[8..], canonicalId);
        BinaryPrimitives.WriteUInt16LittleEndian(payload[16..], hp);
        BinaryPrimitives.WriteUInt16LittleEndian(payload[18..], maxHp);
        payload[20] = flagsRaw;
        payload[21] = subSector;
        BinaryPrimitives.WriteUInt32LittleEndian(payload[22..], revision);
        BinaryPrimitives.WriteUInt32LittleEndian(payload[26..], fireStartTick);
        return TryFormatFrame(destination, seq, tick, DeltaRecordKind.BuildingDamage, payload, out bytesWritten);
    }

    public static bool TryDecodeBuildingDamage(
        ReadOnlySpan<byte> payload,
        out int cellX,
        out int cellY,
        out ulong canonicalId,
        out ushort hp,
        out ushort maxHp,
        out BuildingDamageFlags flags,
        out byte subSector,
        out uint revision,
        out uint fireStartTick)
    {
        if (payload.Length != BuildingDamagePayloadSize)
        {
            cellX = 0;
            cellY = 0;
            canonicalId = 0;
            hp = 0;
            maxHp = 0;
            flags = default;
            subSector = 0;
            revision = 0;
            fireStartTick = 0;
            return false;
        }

        cellX = BinaryPrimitives.ReadInt32LittleEndian(payload[0..]);
        cellY = BinaryPrimitives.ReadInt32LittleEndian(payload[4..]);
        canonicalId = BinaryPrimitives.ReadUInt64LittleEndian(payload[8..]);
        hp = BinaryPrimitives.ReadUInt16LittleEndian(payload[16..]);
        maxHp = BinaryPrimitives.ReadUInt16LittleEndian(payload[18..]);
        flags = new BuildingDamageFlags(payload[20]);
        subSector = payload[21];
        revision = BinaryPrimitives.ReadUInt32LittleEndian(payload[22..]);
        fireStartTick = BinaryPrimitives.ReadUInt32LittleEndian(payload[26..]);
        return true;
    }

    /// <summary>Zero-allocation formatter for a <see cref="DeltaRecordKind.RazedSector"/> frame.</summary>
    public static bool TryFormatRazedSectorFrame(
        Span<byte> destination,
        ulong seq,
        uint tick,
        int cellX,
        int cellY,
        uint revision,
        in RazedSectorMask mask,
        out int bytesWritten)
    {
        Span<byte> payload = stackalloc byte[RazedSectorPayloadSize];
        BinaryPrimitives.WriteInt32LittleEndian(payload[0..], cellX);
        BinaryPrimitives.WriteInt32LittleEndian(payload[4..], cellY);
        BinaryPrimitives.WriteUInt32LittleEndian(payload[8..], revision);
        mask.WriteTo(payload[12..]);
        return TryFormatFrame(destination, seq, tick, DeltaRecordKind.RazedSector, payload, out bytesWritten);
    }

    public static bool TryDecodeRazedSector(
        ReadOnlySpan<byte> payload,
        out int cellX,
        out int cellY,
        out uint revision,
        out RazedSectorMask mask)
    {
        if (payload.Length != RazedSectorPayloadSize)
        {
            cellX = 0;
            cellY = 0;
            revision = 0;
            mask = default;
            return false;
        }

        cellX = BinaryPrimitives.ReadInt32LittleEndian(payload[0..]);
        cellY = BinaryPrimitives.ReadInt32LittleEndian(payload[4..]);
        revision = BinaryPrimitives.ReadUInt32LittleEndian(payload[8..]);
        mask = RazedSectorMask.ReadFrom(payload[12..]);
        return true;
    }

    /// <summary>Zero-allocation formatter for a <see cref="DeltaRecordKind.LandmarkDamage"/> frame.</summary>
    public static bool TryFormatLandmarkDamageFrame(
        Span<byte> destination,
        ulong seq,
        uint tick,
        ulong landmarkKey,
        ushort hp,
        ushort maxHp,
        byte flagsRaw,
        uint landmarkRevision,
        uint fireStartTick,
        out int bytesWritten)
    {
        Span<byte> payload = stackalloc byte[LandmarkDamagePayloadSize];
        BinaryPrimitives.WriteUInt64LittleEndian(payload[0..], landmarkKey);
        BinaryPrimitives.WriteUInt16LittleEndian(payload[8..], hp);
        BinaryPrimitives.WriteUInt16LittleEndian(payload[10..], maxHp);
        payload[12] = flagsRaw;
        BinaryPrimitives.WriteUInt32LittleEndian(payload[13..], landmarkRevision);
        BinaryPrimitives.WriteUInt32LittleEndian(payload[17..], fireStartTick);
        return TryFormatFrame(destination, seq, tick, DeltaRecordKind.LandmarkDamage, payload, out bytesWritten);
    }

    public static bool TryDecodeLandmarkDamage(
        ReadOnlySpan<byte> payload,
        out ulong landmarkKey,
        out ushort hp,
        out ushort maxHp,
        out BuildingDamageFlags flags,
        out uint landmarkRevision,
        out uint fireStartTick)
    {
        if (payload.Length != LandmarkDamagePayloadSize)
        {
            landmarkKey = 0;
            hp = 0;
            maxHp = 0;
            flags = default;
            landmarkRevision = 0;
            fireStartTick = 0;
            return false;
        }

        landmarkKey = BinaryPrimitives.ReadUInt64LittleEndian(payload[0..]);
        hp = BinaryPrimitives.ReadUInt16LittleEndian(payload[8..]);
        maxHp = BinaryPrimitives.ReadUInt16LittleEndian(payload[10..]);
        flags = new BuildingDamageFlags(payload[12]);
        landmarkRevision = BinaryPrimitives.ReadUInt32LittleEndian(payload[13..]);
        fireStartTick = BinaryPrimitives.ReadUInt32LittleEndian(payload[17..]);
        return true;
    }

    public static byte[] EncodeWeatherAndTimePayload(
        bool hasTimeOfDay,
        double utcHours,
        int dayOfYear,
        ulong weatherSeed,
        string weatherPresetId,
        string weatherBlobSha256)
    {
        using var ms = new MemoryStream(128);
        using var bw = new BinaryWriter(ms, Encoding.UTF8, leaveOpen: true);
        bw.Write(hasTimeOfDay ? (byte)1 : (byte)0);
        bw.Write(SessionWorldMetadata.SanitizeUtcHours(utcHours));
        bw.Write(SessionWorldMetadata.SanitizeDayOfYear(dayOfYear));
        bw.Write(weatherSeed);
        WriteLengthPrefixedString(bw, weatherPresetId ?? "calm");
        WriteLengthPrefixedString(bw, weatherBlobSha256 ?? "");
        bw.Flush();
        return ms.ToArray();
    }

    public static bool TryDecodeWeatherAndTimePayload(
        ReadOnlySpan<byte> payload,
        out bool hasTimeOfDay,
        out double utcHours,
        out int dayOfYear,
        out ulong weatherSeed,
        out string weatherPresetId,
        out string weatherBlobSha256)
    {
        hasTimeOfDay = false;
        utcHours = 12.0;
        dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear;
        weatherSeed = WeatherSeed.DefaultSessionSeed;
        weatherPresetId = "calm";
        weatherBlobSha256 = "";

        if (payload.Length < 1 + 8 + 4 + 8 + 4)
        {
            return false;
        }

        int offset = 0;
        hasTimeOfDay = payload[offset++] != 0;
        utcHours = ReadDouble(payload, ref offset);
        dayOfYear = BinaryPrimitives.ReadInt32LittleEndian(payload[offset..]);
        offset += 4;
        weatherSeed = BinaryPrimitives.ReadUInt64LittleEndian(payload[offset..]);
        offset += 8;
        if (!TryReadLengthPrefixedString(payload, ref offset, out weatherPresetId))
        {
            return false;
        }

        if (!TryReadLengthPrefixedString(payload, ref offset, out weatherBlobSha256))
        {
            return false;
        }

        return offset == payload.Length;
    }

    public static byte[] EncodePlacedItemPayload(PlacedWorldItem item)
    {
        ArgumentNullException.ThrowIfNull(item);
        using var ms = new MemoryStream(128);
        using var bw = new BinaryWriter(ms, Encoding.UTF8, leaveOpen: true);
        bw.Write(item.ItemId);
        WriteLengthPrefixedString(bw, item.Kind);
        WriteLengthPrefixedString(bw, item.Label);
        bw.Write(item.EastM);
        bw.Write(item.NorthM);
        bw.Write(item.AltitudeM);
        bw.Write(item.YawDeg);
        bw.Write(item.OwnerId);
        bw.Write(item.CreatedTick);
        bw.Write(item.Flags);
        bw.Flush();
        return ms.ToArray();
    }

    public static bool TryDecodePlacedItemPayload(ReadOnlySpan<byte> payload, out PlacedWorldItem item)
    {
        item = new PlacedWorldItem();
        if (payload.Length < 8 + 4 + 4 + 32 + 1 + 4 + 4)
        {
            return false;
        }

        int offset = 0;
        ulong itemId = BinaryPrimitives.ReadUInt64LittleEndian(payload[offset..]);
        offset += 8;
        if (!TryReadLengthPrefixedString(payload, ref offset, out string kind)) return false;
        if (!TryReadLengthPrefixedString(payload, ref offset, out string label)) return false;
        if (offset + 41 > payload.Length) return false;
        double east = ReadDouble(payload, ref offset);
        double north = ReadDouble(payload, ref offset);
        double alt = ReadDouble(payload, ref offset);
        double yaw = ReadDouble(payload, ref offset);
        byte ownerId = payload[offset++];
        uint createdTick = BinaryPrimitives.ReadUInt32LittleEndian(payload[offset..]);
        offset += 4;
        uint flags = BinaryPrimitives.ReadUInt32LittleEndian(payload[offset..]);
        offset += 4;
        if (offset != payload.Length) return false;

        item = new PlacedWorldItem
        {
            ItemId = itemId,
            Kind = kind,
            Label = label,
            EastM = east,
            NorthM = north,
            AltitudeM = alt,
            YawDeg = yaw,
            OwnerId = ownerId,
            CreatedTick = createdTick,
            Flags = flags,
        };
        return true;
    }

    public static bool TryFormatPlacedItemRemoveFrame(
        Span<byte> destination,
        ulong seq,
        uint tick,
        ulong itemId,
        out int bytesWritten)
    {
        Span<byte> payload = stackalloc byte[PlacedItemRemovePayloadSize];
        BinaryPrimitives.WriteUInt64LittleEndian(payload, itemId);
        return TryFormatFrame(destination, seq, tick, DeltaRecordKind.PlacedItemRemove, payload, out bytesWritten);
    }

    public static byte[] EncodeAirfieldStatePayload(AirfieldSessionState state)
    {
        ArgumentNullException.ThrowIfNull(state);
        using var ms = new MemoryStream(96);
        using var bw = new BinaryWriter(ms, Encoding.UTF8, leaveOpen: true);
        WriteLengthPrefixedString(bw, state.AirfieldId);
        bw.Write(state.FuelStockKg);
        bw.Write(state.MunitionsStockKg);
        bw.Write(state.ReadinessPercent);
        bw.Write(state.ActiveSorties);
        bw.Write(state.CompletedSorties);
        bw.Flush();
        return ms.ToArray();
    }

    public static bool TryDecodeAirfieldStatePayload(ReadOnlySpan<byte> payload, out AirfieldSessionState state)
    {
        state = new AirfieldSessionState();
        int offset = 0;
        if (!TryReadLengthPrefixedString(payload, ref offset, out string airfieldId)) return false;
        if (offset + 28 != payload.Length) return false;
        double fuel = ReadDouble(payload, ref offset);
        double munitions = ReadDouble(payload, ref offset);
        int readiness = BinaryPrimitives.ReadInt32LittleEndian(payload[offset..]);
        offset += 4;
        uint active = BinaryPrimitives.ReadUInt32LittleEndian(payload[offset..]);
        offset += 4;
        uint completed = BinaryPrimitives.ReadUInt32LittleEndian(payload[offset..]);
        state = new AirfieldSessionState
        {
            AirfieldId = airfieldId,
            FuelStockKg = fuel,
            MunitionsStockKg = munitions,
            ReadinessPercent = readiness,
            ActiveSorties = active,
            CompletedSorties = completed,
        };
        return true;
    }

    public static byte[] EncodeSortiePayload(SortieRecord sortie)
    {
        ArgumentNullException.ThrowIfNull(sortie);
        using var ms = new MemoryStream(128);
        using var bw = new BinaryWriter(ms, Encoding.UTF8, leaveOpen: true);
        bw.Write(sortie.SortieId);
        bw.Write(sortie.PlayerId);
        WriteLengthPrefixedString(bw, sortie.Callsign);
        WriteLengthPrefixedString(bw, sortie.AircraftId);
        WriteLengthPrefixedString(bw, sortie.AirfieldId);
        bw.Write(sortie.StartTick);
        bw.Write(sortie.EndTick);
        bw.Write((byte)sortie.Status);
        bw.Flush();
        return ms.ToArray();
    }

    public static bool TryDecodeSortiePayload(ReadOnlySpan<byte> payload, out SortieRecord sortie)
    {
        sortie = new SortieRecord();
        if (payload.Length < 9) return false;
        int offset = 0;
        ulong sortieId = BinaryPrimitives.ReadUInt64LittleEndian(payload[offset..]);
        offset += 8;
        byte playerId = payload[offset++];
        if (!TryReadLengthPrefixedString(payload, ref offset, out string callsign)) return false;
        if (!TryReadLengthPrefixedString(payload, ref offset, out string aircraftId)) return false;
        if (!TryReadLengthPrefixedString(payload, ref offset, out string airfieldId)) return false;
        if (offset + 9 != payload.Length) return false;
        uint startTick = BinaryPrimitives.ReadUInt32LittleEndian(payload[offset..]);
        offset += 4;
        uint endTick = BinaryPrimitives.ReadUInt32LittleEndian(payload[offset..]);
        offset += 4;
        var status = (SortieStatus)payload[offset];
        sortie = new SortieRecord
        {
            SortieId = sortieId,
            PlayerId = playerId,
            Callsign = callsign,
            AircraftId = aircraftId,
            AirfieldId = airfieldId,
            StartTick = startTick,
            EndTick = endTick,
            Status = status,
        };
        return true;
    }

    public static byte[] EncodeCheckpointMarkerPayload(
        string destructionSha256,
        string itemsSha256,
        ulong snapshotSeq)
    {
        using var ms = new MemoryStream(160);
        using var bw = new BinaryWriter(ms, Encoding.UTF8, leaveOpen: true);
        bw.Write(snapshotSeq);
        WriteLengthPrefixedString(bw, destructionSha256 ?? "");
        WriteLengthPrefixedString(bw, itemsSha256 ?? "");
        bw.Flush();
        return ms.ToArray();
    }

    public static bool TryDecodeCheckpointMarkerPayload(
        ReadOnlySpan<byte> payload,
        out ulong snapshotSeq,
        out string destructionSha256,
        out string itemsSha256)
    {
        snapshotSeq = 0;
        destructionSha256 = "";
        itemsSha256 = "";
        if (payload.Length < 8) return false;
        int offset = 0;
        snapshotSeq = BinaryPrimitives.ReadUInt64LittleEndian(payload[offset..]);
        offset += 8;
        if (!TryReadLengthPrefixedString(payload, ref offset, out destructionSha256)) return false;
        if (!TryReadLengthPrefixedString(payload, ref offset, out itemsSha256)) return false;
        return offset == payload.Length;
    }

    public static bool TryReadFrame(
        ReadOnlySpan<byte> buffer,
        out ParsedDeltaFrame frame,
        out int consumedBytes)
    {
        frame = default;
        consumedBytes = 0;
        if (buffer.Length < FrameOverhead)
        {
            return false;
        }

        uint magic = BinaryPrimitives.ReadUInt32LittleEndian(buffer);
        if (magic != FrameMagic)
        {
            return false;
        }

        ulong seq = BinaryPrimitives.ReadUInt64LittleEndian(buffer[4..]);
        uint tick = BinaryPrimitives.ReadUInt32LittleEndian(buffer[12..]);
        var kind = (DeltaRecordKind)buffer[16];
        int payloadLen = BinaryPrimitives.ReadInt32LittleEndian(buffer[17..]);
        if (payloadLen < 0 || payloadLen > MaxPayloadBytes)
        {
            return false;
        }

        int totalLen = FrameOverhead + payloadLen;
        if (buffer.Length < totalLen)
        {
            return false;
        }

        int crcOffset = FrameHeaderSize + payloadLen;
        uint expectedCrc = BinaryPrimitives.ReadUInt32LittleEndian(buffer[crcOffset..]);
        uint actualCrc = Crc32.Compute(buffer.Slice(4, crcOffset - 4));
        if (expectedCrc != actualCrc)
        {
            return false;
        }

        frame = new ParsedDeltaFrame
        {
            Seq = seq,
            Tick = tick,
            Kind = kind,
            Payload = payloadLen == 0 ? Array.Empty<byte>() : buffer.Slice(FrameHeaderSize, payloadLen).ToArray(),
        };
        consumedBytes = totalLen;
        return true;
    }

    private static void WriteLengthPrefixedString(BinaryWriter bw, string? value)
    {
        if (string.IsNullOrEmpty(value))
        {
            bw.Write((ushort)0);
            return;
        }

        byte[] utf8 = Encoding.UTF8.GetBytes(value);
        if (utf8.Length > ushort.MaxValue)
        {
            throw new ArgumentException($"String exceeds {ushort.MaxValue} UTF-8 bytes.");
        }

        bw.Write((ushort)utf8.Length);
        bw.Write(utf8);
    }

    private static bool TryReadLengthPrefixedString(ReadOnlySpan<byte> src, ref int offset, out string value)
    {
        value = "";
        if (offset + 2 > src.Length)
        {
            return false;
        }

        ushort len = BinaryPrimitives.ReadUInt16LittleEndian(src[offset..]);
        offset += 2;
        if (offset + len > src.Length)
        {
            return false;
        }

        value = len == 0 ? "" : Encoding.UTF8.GetString(src.Slice(offset, len));
        offset += len;
        return true;
    }

    private static double ReadDouble(ReadOnlySpan<byte> src, ref int offset)
    {
        long bits = BinaryPrimitives.ReadInt64LittleEndian(src[offset..]);
        offset += 8;
        return BitConverter.Int64BitsToDouble(bits);
    }
}

/// <summary>
/// Canonical deterministic binary serializer for CAS snapshots of <see cref="WorldDestructionState"/>
/// and session items/airfields/sorties.
/// </summary>
public static class SessionSnapshotCodec
{
    public static ReadOnlySpan<byte> DestructionMagic => "ISDS"u8;
    public static ReadOnlySpan<byte> ItemsMagic => "ISIS"u8;
    public const ushort Version = 1;

    public static byte[] EncodeDestructionSnapshot(WorldDestructionState state)
    {
        ArgumentNullException.ThrowIfNull(state);

        int cellCount = state.ActiveCellCount;
        var cells = new ActiveCellSnapshotInfo[cellCount];
        for (int i = 0; i < cellCount; i++)
        {
            cells[i] = state.GetActiveCellInfo(i);
        }

        Array.Sort(cells, static (a, b) => a.CellKey.CompareTo(b.CellKey));

        int activeExportCount = 0;
        for (int i = 0; i < cellCount; i++)
        {
            if (cells[i].TrackedCount > 0 || cells[i].HasRazedSectors || cells[i].Revision > 0)
            {
                activeExportCount++;
            }
        }

        using var ms = new MemoryStream(1024);
        using var bw = new BinaryWriter(ms, Encoding.UTF8, leaveOpen: true);
        bw.Write(DestructionMagic);
        bw.Write(Version);
        bw.Write((ushort)0);
        bw.Write(activeExportCount);

        Span<byte> maskBytes = stackalloc byte[RazedSectorMask.ByteSize];
        PersistentBuildingEntry[] scratchEntries = Array.Empty<PersistentBuildingEntry>();

        for (int i = 0; i < cellCount; i++)
        {
            ActiveCellSnapshotInfo info = cells[i];
            if (info.TrackedCount == 0 && !info.HasRazedSectors && info.Revision == 0)
            {
                continue;
            }

            bw.Write(info.CellX);
            bw.Write(info.CellY);
            bw.Write(info.Revision);
            RazedSectorMask mask = state.GetRazedMask(info.CellX, info.CellY);
            mask.WriteTo(maskBytes);
            bw.Write(maskBytes);

            int tracked = info.TrackedCount;
            if (tracked > scratchEntries.Length)
            {
                scratchEntries = new PersistentBuildingEntry[tracked];
            }

            int copied = state.CopyCellPersistentEntries(info.CellX, info.CellY, scratchEntries.AsSpan(0, tracked));
            Array.Sort(scratchEntries, 0, copied, Comparer<PersistentBuildingEntry>.Create(
                static (a, b) => a.CanonicalId.CompareTo(b.CanonicalId)));

            bw.Write(copied);
            for (int e = 0; e < copied; e++)
            {
                PersistentBuildingEntry item = scratchEntries[e];
                bw.Write(item.CanonicalId);
                bw.Write(item.Hp);
                bw.Write(item.MaxHp);
                bw.Write(item.Flags.Raw);
                bw.Write(item.SubSector);
                bw.Write(item.LastChangedRev);
                bw.Write(item.FireStartTick);
            }
        }

        bw.Write(state.LandmarkRevision);
        int landmarkCount = state.TrackedLandmarkCount;
        var landmarks = landmarkCount > 0 ? new PersistentLandmarkEntry[landmarkCount] : Array.Empty<PersistentLandmarkEntry>();
        int copiedLm = state.CopyLandmarkPersistentEntries(landmarks);
        if (copiedLm > 1)
        {
            Array.Sort(landmarks, 0, copiedLm, Comparer<PersistentLandmarkEntry>.Create(
                static (a, b) => a.Key.CompareTo(b.Key)));
        }

        bw.Write(copiedLm);
        for (int i = 0; i < copiedLm; i++)
        {
            PersistentLandmarkEntry lm = landmarks[i];
            bw.Write(lm.Key);
            bw.Write(lm.Hp);
            bw.Write(lm.MaxHp);
            bw.Write(lm.Flags.Raw);
            bw.Write(lm.FireStartTick);
        }

        bw.Flush();
        return ms.ToArray();
    }

    public static bool TryDecodeDestructionSnapshot(ReadOnlySpan<byte> data, WorldDestructionState target)
    {
        ArgumentNullException.ThrowIfNull(target);
        if (data.Length < 16 || !data[..4].SequenceEqual(DestructionMagic))
        {
            return false;
        }

        ushort version = BinaryPrimitives.ReadUInt16LittleEndian(data[4..]);
        if (version != Version)
        {
            return false;
        }

        int offset = 8;
        int cellCount = BinaryPrimitives.ReadInt32LittleEndian(data[offset..]);
        offset += 4;
        if (cellCount < 0)
        {
            return false;
        }

        target.Reset();
        PersistentBuildingEntry[] entryScratch = Array.Empty<PersistentBuildingEntry>();

        for (int c = 0; c < cellCount; c++)
        {
            if (offset + 4 + 4 + 4 + RazedSectorMask.ByteSize + 4 > data.Length)
            {
                return false;
            }

            int cellX = BinaryPrimitives.ReadInt32LittleEndian(data[offset..]);
            offset += 4;
            int cellY = BinaryPrimitives.ReadInt32LittleEndian(data[offset..]);
            offset += 4;
            uint revision = BinaryPrimitives.ReadUInt32LittleEndian(data[offset..]);
            offset += 4;
            RazedSectorMask mask = RazedSectorMask.ReadFrom(data[offset..]);
            offset += RazedSectorMask.ByteSize;
            int count = BinaryPrimitives.ReadInt32LittleEndian(data[offset..]);
            offset += 4;
            if (count < 0 || offset + count * 22 > data.Length)
            {
                return false;
            }

            if (count > entryScratch.Length)
            {
                entryScratch = new PersistentBuildingEntry[count];
            }

            for (int i = 0; i < count; i++)
            {
                ulong id = BinaryPrimitives.ReadUInt64LittleEndian(data[offset..]);
                offset += 8;
                ushort hp = BinaryPrimitives.ReadUInt16LittleEndian(data[offset..]);
                offset += 2;
                ushort maxHp = BinaryPrimitives.ReadUInt16LittleEndian(data[offset..]);
                offset += 2;
                var flags = new BuildingDamageFlags(data[offset++]);
                byte subSector = data[offset++];
                uint lastRev = BinaryPrimitives.ReadUInt32LittleEndian(data[offset..]);
                offset += 4;
                uint fireTick = BinaryPrimitives.ReadUInt32LittleEndian(data[offset..]);
                offset += 4;
                entryScratch[i] = new PersistentBuildingEntry(id, hp, maxHp, flags, subSector, lastRev, fireTick);
            }

            target.RestoreCellPersistentState(cellX, cellY, revision, in mask, entryScratch.AsSpan(0, count));
        }

        if (offset + 8 > data.Length)
        {
            return false;
        }

        uint landmarkRev = BinaryPrimitives.ReadUInt32LittleEndian(data[offset..]);
        offset += 4;
        int lmCount = BinaryPrimitives.ReadInt32LittleEndian(data[offset..]);
        offset += 4;
        if (lmCount < 0 || offset + lmCount * 17 != data.Length)
        {
            return false;
        }

        var landmarks = lmCount > 0 ? new PersistentLandmarkEntry[lmCount] : Array.Empty<PersistentLandmarkEntry>();
        for (int i = 0; i < lmCount; i++)
        {
            ulong key = BinaryPrimitives.ReadUInt64LittleEndian(data[offset..]);
            offset += 8;
            ushort hp = BinaryPrimitives.ReadUInt16LittleEndian(data[offset..]);
            offset += 2;
            ushort maxHp = BinaryPrimitives.ReadUInt16LittleEndian(data[offset..]);
            offset += 2;
            var flags = new BuildingDamageFlags(data[offset++]);
            uint fireTick = BinaryPrimitives.ReadUInt32LittleEndian(data[offset..]);
            offset += 4;
            landmarks[i] = new PersistentLandmarkEntry(key, hp, maxHp, flags, fireTick);
        }

        target.RestoreLandmarkPersistentState(landmarkRev, landmarks);
        return true;
    }

    public static byte[] EncodeItemsAndSortiesSnapshot(SessionWorldSnapshot world)
    {
        ArgumentNullException.ThrowIfNull(world);
        using var ms = new MemoryStream(512);
        using var bw = new BinaryWriter(ms, Encoding.UTF8, leaveOpen: true);
        bw.Write(ItemsMagic);
        bw.Write(Version);
        bw.Write((ushort)0);

        bw.Write(world.PlacedItems.Count);
        foreach (PlacedWorldItem item in world.PlacedItems.Values)
        {
            byte[] payload = DeltaJournalCodec.EncodePlacedItemPayload(item);
            bw.Write(payload.Length);
            bw.Write(payload);
        }

        bw.Write(world.Airfields.Count);
        foreach (AirfieldSessionState af in world.Airfields.Values)
        {
            byte[] payload = DeltaJournalCodec.EncodeAirfieldStatePayload(af);
            bw.Write(payload.Length);
            bw.Write(payload);
        }

        bw.Write(world.Sorties.Count);
        foreach (SortieRecord sortie in world.Sorties.Values)
        {
            byte[] payload = DeltaJournalCodec.EncodeSortiePayload(sortie);
            bw.Write(payload.Length);
            bw.Write(payload);
        }

        bw.Flush();
        return ms.ToArray();
    }

    public static bool TryDecodeItemsAndSortiesSnapshot(ReadOnlySpan<byte> data, SessionWorldSnapshot target)
    {
        ArgumentNullException.ThrowIfNull(target);
        if (data.Length < 12 || !data[..4].SequenceEqual(ItemsMagic))
        {
            return false;
        }

        ushort version = BinaryPrimitives.ReadUInt16LittleEndian(data[4..]);
        if (version != Version)
        {
            return false;
        }

        int offset = 8;
        target.PlacedItems.Clear();
        target.Airfields.Clear();
        target.Sorties.Clear();

        if (!TryReadCount(data, ref offset, out int itemCount)) return false;
        for (int i = 0; i < itemCount; i++)
        {
            if (!TryReadBlob(data, ref offset, out ReadOnlySpan<byte> blob)
                || !DeltaJournalCodec.TryDecodePlacedItemPayload(blob, out PlacedWorldItem item))
            {
                return false;
            }

            target.PlacedItems[item.ItemId] = item;
        }

        if (!TryReadCount(data, ref offset, out int afCount)) return false;
        for (int i = 0; i < afCount; i++)
        {
            if (!TryReadBlob(data, ref offset, out ReadOnlySpan<byte> blob)
                || !DeltaJournalCodec.TryDecodeAirfieldStatePayload(blob, out AirfieldSessionState af))
            {
                return false;
            }

            target.Airfields[af.AirfieldId] = af;
        }

        if (!TryReadCount(data, ref offset, out int sortieCount)) return false;
        for (int i = 0; i < sortieCount; i++)
        {
            if (!TryReadBlob(data, ref offset, out ReadOnlySpan<byte> blob)
                || !DeltaJournalCodec.TryDecodeSortiePayload(blob, out SortieRecord sortie))
            {
                return false;
            }

            target.Sorties[sortie.SortieId] = sortie;
        }

        return offset == data.Length;
    }

    private static bool TryReadCount(ReadOnlySpan<byte> src, ref int offset, out int count)
    {
        if (offset + 4 > src.Length)
        {
            count = 0;
            return false;
        }

        count = BinaryPrimitives.ReadInt32LittleEndian(src[offset..]);
        offset += 4;
        return count >= 0;
    }

    private static bool TryReadBlob(ReadOnlySpan<byte> src, ref int offset, out ReadOnlySpan<byte> blob)
    {
        blob = default;
        if (offset + 4 > src.Length) return false;
        int len = BinaryPrimitives.ReadInt32LittleEndian(src[offset..]);
        offset += 4;
        if (len < 0 || offset + len > src.Length) return false;
        blob = src.Slice(offset, len);
        offset += len;
        return true;
    }
}

public readonly record struct CasPutResult(string Sha256, int ByteLength, bool Deduplicated);

public sealed class CasChunkIndexEntry
{
    public string Sha256 { get; set; } = "";
    public string Kind { get; set; } = "blob";
    public int ByteLength { get; set; }
}

public sealed class CasVerificationResult
{
    public int VerifiedChunks { get; set; }
    public List<string> Errors { get; } = new();
    public bool IsValid => Errors.Count == 0;
}

/// <summary>
/// Content-addressed SHA-256 chunk store under <c>&lt;cas&gt;/chunks/&lt;aa&gt;/&lt;sha256&gt;.chunk</c>
/// with automatic deduplication, atomic temp-file writes, and integrity verification.
/// </summary>
public sealed class CasChunkStore
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = true,
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
    };

    private readonly string _rootDir;
    private readonly string _chunksDir;
    private readonly string _indexPath;
    private readonly SortedDictionary<string, CasChunkIndexEntry> _index = new(StringComparer.Ordinal);

    public CasChunkStore(string casDirectory)
    {
        if (string.IsNullOrWhiteSpace(casDirectory))
        {
            throw new ArgumentException("CAS directory must be non-empty.", nameof(casDirectory));
        }

        _rootDir = casDirectory;
        _chunksDir = Path.Combine(_rootDir, "chunks");
        _indexPath = Path.Combine(_rootDir, "index.json");
        Directory.CreateDirectory(_chunksDir);
        LoadIndex();
    }

    public string RootDirectory => _rootDir;
    public int IndexedChunkCount => _index.Count;

    public static string ComputeSha256Hex(ReadOnlySpan<byte> data)
    {
        Span<byte> hash = stackalloc byte[32];
        SHA256.HashData(data, hash);
        return Convert.ToHexString(hash).ToLowerInvariant();
    }

    public string GetChunkPath(string sha256)
    {
        if (!IsValidSha256Hex(sha256))
        {
            throw new ArgumentException($"Invalid SHA-256 hash '{sha256}'.", nameof(sha256));
        }

        string lower = sha256.ToLowerInvariant();
        return Path.Combine(_chunksDir, lower[..2], lower + ".chunk");
    }

    public CasPutResult Put(ReadOnlySpan<byte> payload, string kind = "blob")
    {
        string sha256 = ComputeSha256Hex(payload);
        string path = GetChunkPath(sha256);
        string? parent = Path.GetDirectoryName(path);
        if (!string.IsNullOrEmpty(parent))
        {
            Directory.CreateDirectory(parent);
        }

        bool deduplicated = false;
        if (File.Exists(path))
        {
            byte[] existing = File.ReadAllBytes(path);
            if (string.Equals(ComputeSha256Hex(existing), sha256, StringComparison.Ordinal))
            {
                deduplicated = true;
            }
        }

        if (!deduplicated)
        {
            string tmpPath = path + ".tmp." + Guid.NewGuid().ToString("N");
            using (var fs = new FileStream(tmpPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                fs.Write(payload);
                fs.Flush(flushToDisk: true);
            }

            File.Move(tmpPath, path, overwrite: true);
        }

        if (!_index.ContainsKey(sha256))
        {
            _index[sha256] = new CasChunkIndexEntry
            {
                Sha256 = sha256,
                Kind = string.IsNullOrWhiteSpace(kind) ? "blob" : kind,
                ByteLength = payload.Length,
            };
            SaveIndex();
        }

        return new CasPutResult(sha256, payload.Length, deduplicated);
    }

    public bool TryGet(string sha256, out byte[] payload, out string? error)
    {
        payload = Array.Empty<byte>();
        error = null;
        if (!IsValidSha256Hex(sha256))
        {
            error = $"Invalid SHA-256 '{sha256}'.";
            return false;
        }

        string lower = sha256.ToLowerInvariant();
        string path = GetChunkPath(lower);
        if (!File.Exists(path))
        {
            error = $"Missing CAS chunk '{lower}'.";
            return false;
        }

        byte[] bytes = File.ReadAllBytes(path);
        string actual = ComputeSha256Hex(bytes);
        if (!string.Equals(actual, lower, StringComparison.Ordinal))
        {
            error = $"CAS chunk integrity mismatch for '{lower}': actual '{actual}'.";
            return false;
        }

        payload = bytes;
        return true;
    }

    public CasVerificationResult VerifyAll()
    {
        var result = new CasVerificationResult();
        var seen = new HashSet<string>(StringComparer.Ordinal);

        foreach (CasChunkIndexEntry entry in _index.Values)
        {
            seen.Add(entry.Sha256);
            if (!TryGet(entry.Sha256, out byte[] payload, out string? error))
            {
                result.Errors.Add(error ?? $"Failed verifying '{entry.Sha256}'.");
                continue;
            }

            if (payload.Length != entry.ByteLength)
            {
                result.Errors.Add($"Chunk '{entry.Sha256}' length {payload.Length} != indexed {entry.ByteLength}.");
                continue;
            }

            result.VerifiedChunks++;
        }

        if (Directory.Exists(_chunksDir))
        {
            string[] files = Directory.GetFiles(_chunksDir, "*.chunk", SearchOption.AllDirectories);
            Array.Sort(files, StringComparer.Ordinal);
            for (int i = 0; i < files.Length; i++)
            {
                string fileName = Path.GetFileNameWithoutExtension(files[i]);
                if (!seen.Contains(fileName))
                {
                    if (!TryGet(fileName, out _, out string? error))
                    {
                        result.Errors.Add(error ?? $"Failed verifying unindexed chunk '{fileName}'.");
                    }
                    else
                    {
                        result.VerifiedChunks++;
                    }
                }
            }
        }

        return result;
    }

    public List<string> ListChunks()
    {
        var list = new List<string>(_index.Keys);
        list.Sort(StringComparer.Ordinal);
        return list;
    }

    public static bool IsValidSha256Hex(string? value)
    {
        if (string.IsNullOrEmpty(value) || value.Length != 64)
        {
            return false;
        }

        for (int i = 0; i < value.Length; i++)
        {
            char c = value[i];
            bool hex = (c >= '0' && c <= '9')
                || (c >= 'a' && c <= 'f')
                || (c >= 'A' && c <= 'F');
            if (!hex) return false;
        }

        return true;
    }

    private void LoadIndex()
    {
        _index.Clear();
        if (!File.Exists(_indexPath))
        {
            return;
        }

        string json = File.ReadAllText(_indexPath, Encoding.UTF8);
        List<CasChunkIndexEntry>? entries = JsonSerializer.Deserialize<List<CasChunkIndexEntry>>(json, JsonOptions);
        if (entries is null)
        {
            return;
        }

        for (int i = 0; i < entries.Count; i++)
        {
            CasChunkIndexEntry entry = entries[i];
            if (IsValidSha256Hex(entry.Sha256))
            {
                entry.Sha256 = entry.Sha256.ToLowerInvariant();
                _index[entry.Sha256] = entry;
            }
        }
    }

    private void SaveIndex()
    {
        var list = new List<CasChunkIndexEntry>(_index.Values);
        string json = JsonSerializer.Serialize(list, JsonOptions);
        SessionFileIo.WriteTextAtomic(_indexPath, json);
    }
}

public readonly record struct DeltaJournalReplayResult(
    int RecordsReplayed,
    ulong LastSeq,
    long ValidByteLength,
    long TruncatedTailBytes);

/// <summary>
/// Append-only CRC32-framed binary write-ahead delta journal (<c>deltas.wal</c>) with
/// partial-tail truncation tolerance and zero-allocation encoding for building/razed/landmark records.
/// </summary>
public sealed class DeltaJournal : IDisposable
{
    private readonly string _walPath;
    private FileStream? _stream;
    private ulong _nextSeq = 1;

    public DeltaJournal(string walPath)
    {
        if (string.IsNullOrWhiteSpace(walPath))
        {
            throw new ArgumentException("WAL path must be non-empty.", nameof(walPath));
        }

        _walPath = walPath;
        string? dir = Path.GetDirectoryName(_walPath);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }
    }

    public string WalPath => _walPath;
    public ulong NextSeq => _nextSeq;
    public ulong LastWrittenSeq => _nextSeq > 1 ? _nextSeq - 1 : 0;

    public DeltaJournalReplayResult Replay(Action<ParsedDeltaFrame>? onRecord, bool repairTruncatedTail = true)
    {
        CloseStream();

        if (!File.Exists(_walPath))
        {
            EnsureHeader();
            return new DeltaJournalReplayResult(0, 0, DeltaJournalCodec.FileHeaderSize, 0);
        }

        byte[] allBytes = File.ReadAllBytes(_walPath);
        if (allBytes.Length < DeltaJournalCodec.FileHeaderSize
            || !DeltaJournalCodec.TryValidateFileHeader(allBytes))
        {
            throw new InvalidDataException($"Corrupt delta journal header in '{_walPath}'.");
        }

        int offset = DeltaJournalCodec.FileHeaderSize;
        int replayed = 0;
        ulong lastSeq = 0;

        while (offset < allBytes.Length)
        {
            ReadOnlySpan<byte> slice = allBytes.AsSpan(offset);
            if (!DeltaJournalCodec.TryReadFrame(slice, out ParsedDeltaFrame frame, out int consumed))
            {
                break;
            }

            onRecord?.Invoke(frame);
            replayed++;
            if (frame.Seq > lastSeq)
            {
                lastSeq = frame.Seq;
            }

            offset += consumed;
        }

        long truncatedBytes = allBytes.Length - offset;
        if (truncatedBytes > 0 && repairTruncatedTail)
        {
            using var fs = new FileStream(_walPath, FileMode.Open, FileAccess.Write, FileShare.Read);
            fs.SetLength(offset);
            fs.Flush(flushToDisk: true);
        }

        _nextSeq = lastSeq + 1;
        return new DeltaJournalReplayResult(replayed, lastSeq, offset, truncatedBytes);
    }

    public ulong AppendRawFrame(ReadOnlySpan<byte> formattedFrame, bool flushToDisk = false)
    {
        EnsureOpenForAppend();
        _stream!.Write(formattedFrame);
        if (flushToDisk)
        {
            _stream.Flush(flushToDisk: true);
        }

        return _nextSeq++;
    }

    public ulong AppendBuildingDamage(
        uint tick,
        int cellX,
        int cellY,
        ulong canonicalId,
        ushort hp,
        ushort maxHp,
        BuildingDamageFlags flags,
        byte subSector,
        uint revision,
        uint fireStartTick,
        bool flushToDisk = false)
    {
        ulong seq = _nextSeq;
        Span<byte> buf = stackalloc byte[DeltaJournalCodec.FrameOverhead + DeltaJournalCodec.BuildingDamagePayloadSize];
        if (!DeltaJournalCodec.TryFormatBuildingDamageFrame(
                buf, seq, tick, cellX, cellY, canonicalId, hp, maxHp, flags.Raw, subSector, revision, fireStartTick,
                out int written))
        {
            throw new InvalidOperationException("Failed to format building damage frame.");
        }

        return AppendRawFrame(buf[..written], flushToDisk);
    }

    public ulong AppendRazedSector(
        uint tick,
        int cellX,
        int cellY,
        uint revision,
        in RazedSectorMask mask,
        bool flushToDisk = false)
    {
        ulong seq = _nextSeq;
        Span<byte> buf = stackalloc byte[DeltaJournalCodec.FrameOverhead + DeltaJournalCodec.RazedSectorPayloadSize];
        if (!DeltaJournalCodec.TryFormatRazedSectorFrame(buf, seq, tick, cellX, cellY, revision, in mask, out int written))
        {
            throw new InvalidOperationException("Failed to format razed sector frame.");
        }

        return AppendRawFrame(buf[..written], flushToDisk);
    }

    public ulong AppendLandmarkDamage(
        uint tick,
        ulong landmarkKey,
        ushort hp,
        ushort maxHp,
        BuildingDamageFlags flags,
        uint landmarkRevision,
        uint fireStartTick,
        bool flushToDisk = false)
    {
        ulong seq = _nextSeq;
        Span<byte> buf = stackalloc byte[DeltaJournalCodec.FrameOverhead + DeltaJournalCodec.LandmarkDamagePayloadSize];
        if (!DeltaJournalCodec.TryFormatLandmarkDamageFrame(
                buf, seq, tick, landmarkKey, hp, maxHp, flags.Raw, landmarkRevision, fireStartTick, out int written))
        {
            throw new InvalidOperationException("Failed to format landmark damage frame.");
        }

        return AppendRawFrame(buf[..written], flushToDisk);
    }

    public ulong AppendPayload(uint tick, DeltaRecordKind kind, ReadOnlySpan<byte> payload, bool flushToDisk = true)
    {
        ulong seq = _nextSeq;
        int totalSize = DeltaJournalCodec.FrameOverhead + payload.Length;
        byte[] buf = new byte[totalSize];
        if (!DeltaJournalCodec.TryFormatFrame(buf, seq, tick, kind, payload, out int written))
        {
            throw new InvalidOperationException($"Failed to format {kind} frame.");
        }

        return AppendRawFrame(buf.AsSpan(0, written), flushToDisk);
    }

    public void Flush()
    {
        _stream?.Flush(flushToDisk: true);
    }

    public void ResetEmpty()
    {
        CloseStream();
        Span<byte> header = stackalloc byte[DeltaJournalCodec.FileHeaderSize];
        DeltaJournalCodec.WriteFileHeader(header);
        string tmp = _walPath + ".tmp." + Guid.NewGuid().ToString("N");
        using (var fs = new FileStream(tmp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
        {
            fs.Write(header);
            fs.Flush(flushToDisk: true);
        }

        File.Move(tmp, _walPath, overwrite: true);
        _nextSeq = 1;
    }

    private void EnsureHeader()
    {
        if (File.Exists(_walPath) && new FileInfo(_walPath).Length >= DeltaJournalCodec.FileHeaderSize)
        {
            return;
        }

        Span<byte> header = stackalloc byte[DeltaJournalCodec.FileHeaderSize];
        DeltaJournalCodec.WriteFileHeader(header);
        using var fs = new FileStream(_walPath, FileMode.Create, FileAccess.Write, FileShare.Read);
        fs.Write(header);
        fs.Flush(flushToDisk: true);
    }

    private void EnsureOpenForAppend()
    {
        if (_stream is not null)
        {
            return;
        }

        EnsureHeader();
        _stream = new FileStream(_walPath, FileMode.Append, FileAccess.Write, FileShare.Read);
    }

    public void CloseStream()
    {
        if (_stream is not null)
        {
            _stream.Flush(flushToDisk: true);
            _stream.Dispose();
            _stream = null;
        }
    }

    public void Dispose()
    {
        CloseStream();
    }
}

public sealed class BackupFileRecord
{
    public string RelativePath { get; set; } = "";
    public string Sha256 { get; set; } = "";
    public long ByteLength { get; set; }
}

public sealed class BackupManifest
{
    public int FormatVersion { get; set; } = SessionWorldMetadata.CurrentFormatVersion;
    public string SessionId { get; set; } = "";
    public string TheatreId { get; set; } = "";
    public string CreatedUtcIso { get; set; } = "";
    public List<BackupFileRecord> Files { get; set; } = new();
}

public sealed class SessionVerifyReport
{
    public bool ManifestPresent { get; set; }
    public int VerifiedCasChunks { get; set; }
    public int JournalRecords { get; set; }
    public long JournalTruncatedTailBytes { get; set; }
    public List<string> Errors { get; } = new();
    public bool IsValid => ManifestPresent && Errors.Count == 0;
}

internal static class SessionFileIo
{
    public static void WriteTextAtomic(string path, string content)
    {
        string? dir = Path.GetDirectoryName(path);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }

        string tmpPath = path + ".tmp." + Guid.NewGuid().ToString("N");
        byte[] bytes = Encoding.UTF8.GetBytes(content);
        using (var fs = new FileStream(tmpPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
        {
            fs.Write(bytes);
            fs.Flush(flushToDisk: true);
        }

        File.Move(tmpPath, path, overwrite: true);
    }

    public static void CopyDirectoryRecursive(string sourceDir, string destinationDir)
    {
        Directory.CreateDirectory(destinationDir);
        string[] files = Directory.GetFiles(sourceDir, "*", SearchOption.AllDirectories);
        Array.Sort(files, StringComparer.Ordinal);
        for (int i = 0; i < files.Length; i++)
        {
            string srcFile = files[i];
            string fileName = Path.GetFileName(srcFile);
            if (fileName.Contains(".tmp.", StringComparison.Ordinal))
            {
                continue;
            }

            string rel = Path.GetRelativePath(sourceDir, srcFile);
            string dstFile = Path.Combine(destinationDir, rel);
            string? parent = Path.GetDirectoryName(dstFile);
            if (!string.IsNullOrEmpty(parent))
            {
                Directory.CreateDirectory(parent);
            }

            File.Copy(srcFile, dstFile, overwrite: true);
        }
    }
}

/// <summary>
/// Authoritative session persistence store combining:
/// <list type="bullet">
///   <item><description><c>manifest.json</c> atomic session header</description></item>
///   <item><description><see cref="CasChunkStore"/> for deduplicated SHA-256 world &amp; weather snapshots</description></item>
///   <item><description><see cref="DeltaJournal"/> for CRC32-framed append-only world mutations</description></item>
///   <item><description>Verified atomic backup/restore snapshots</description></item>
/// </list>
/// </summary>
public sealed class SessionWorldStore : IDisposable
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = true,
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
    };

    private readonly string _rootDir;
    private readonly string _manifestPath;
    private readonly CasChunkStore _cas;
    private readonly DeltaJournal _journal;

    public SessionWorldStore(string sessionDirectory)
    {
        if (string.IsNullOrWhiteSpace(sessionDirectory))
        {
            throw new ArgumentException("Session directory must be non-empty.", nameof(sessionDirectory));
        }

        _rootDir = Path.GetFullPath(sessionDirectory);
        Directory.CreateDirectory(_rootDir);
        _manifestPath = Path.Combine(_rootDir, "manifest.json");
        _cas = new CasChunkStore(Path.Combine(_rootDir, "cas"));
        _journal = new DeltaJournal(Path.Combine(_rootDir, "journal", "deltas.wal"));
    }

    public string RootDirectory => _rootDir;
    public string ManifestPath => _manifestPath;
    public CasChunkStore Cas => _cas;
    public DeltaJournal Journal => _journal;
    public bool HasManifest => File.Exists(_manifestPath);

    public SessionWorldMetadata LoadMetadata()
    {
        if (!File.Exists(_manifestPath))
        {
            return new SessionWorldMetadata();
        }

        string json = File.ReadAllText(_manifestPath, Encoding.UTF8);
        return JsonSerializer.Deserialize<SessionWorldMetadata>(json, JsonOptions)
            ?? new SessionWorldMetadata();
    }

    public void SaveMetadata(SessionWorldMetadata metadata)
    {
        ArgumentNullException.ThrowIfNull(metadata);
        metadata.FormatVersion = SessionWorldMetadata.CurrentFormatVersion;
        metadata.UpdatedUtcIso = DateTimeOffset.UtcNow.ToString("O");
        metadata.JournalLatestSeq = _journal.LastWrittenSeq;
        string json = JsonSerializer.Serialize(metadata, JsonOptions);
        SessionFileIo.WriteTextAtomic(_manifestPath, json);
    }

    public SessionWorldSnapshot LoadOrCreateWorld(
        string sessionId,
        string theatreId,
        out DeltaJournalReplayResult replayResult,
        int destructionMaxTrackedPerCell = WorldDestructionState.DefaultMaxTrackedPerCell,
        DestructionConfig? destructionConfig = null)
    {
        SessionWorldMetadata meta = LoadMetadata();
        if (!HasManifest)
        {
            meta.SessionId = string.IsNullOrWhiteSpace(sessionId) ? "default" : sessionId;
            meta.TheatreId = string.IsNullOrWhiteSpace(theatreId) ? "normandy-1944" : theatreId;
        }

        var destruction = new WorldDestructionState(destructionConfig, maxTrackedPerCell: destructionMaxTrackedPerCell);
        var snapshot = new SessionWorldSnapshot(meta, destruction);

        if (!string.IsNullOrEmpty(meta.DestructionSnapshotSha256))
        {
            if (!_cas.TryGet(meta.DestructionSnapshotSha256, out byte[] blob, out string? error))
            {
                throw new InvalidDataException(error ?? "Failed loading destruction snapshot chunk.");
            }

            if (!SessionSnapshotCodec.TryDecodeDestructionSnapshot(blob, destruction))
            {
                throw new InvalidDataException($"Corrupt destruction snapshot chunk '{meta.DestructionSnapshotSha256}'.");
            }
        }

        if (!string.IsNullOrEmpty(meta.ItemsSnapshotSha256))
        {
            if (!_cas.TryGet(meta.ItemsSnapshotSha256, out byte[] blob, out string? error))
            {
                throw new InvalidDataException(error ?? "Failed loading items snapshot chunk.");
            }

            if (!SessionSnapshotCodec.TryDecodeItemsAndSortiesSnapshot(blob, snapshot))
            {
                throw new InvalidDataException($"Corrupt items snapshot chunk '{meta.ItemsSnapshotSha256}'.");
            }
        }

        if (!string.IsNullOrEmpty(meta.WeatherBlobSha256))
        {
            if (!_cas.TryGet(meta.WeatherBlobSha256, out byte[] wxBlob, out string? error))
            {
                throw new InvalidDataException(error ?? "Failed loading weather snapshot chunk.");
            }

            if (NetProtocol.TryDecodeWeatherMap(wxBlob, out NetWeatherMap wxMap))
            {
                snapshot.RestoredWeatherPreset = wxMap.ToPreset();
                meta.WeatherPresetId = wxMap.PresetName;
                meta.WeatherSeed = wxMap.SessionSeed;
            }
        }

        ulong snapshotSeq = meta.JournalAppliedSeq;
        replayResult = _journal.Replay(frame =>
        {
            if (frame.Seq <= snapshotSeq)
            {
                return;
            }

            ApplyJournalFrame(snapshot, in frame);
        }, repairTruncatedTail: true);

        if (replayResult.LastSeq > meta.JournalLatestSeq)
        {
            meta.JournalLatestSeq = replayResult.LastSeq;
        }

        if (!HasManifest)
        {
            SaveMetadata(meta);
        }

        return snapshot;
    }

    public string StoreWeatherPreset(WeatherPreset weather, ulong weatherSeed)
    {
        ArgumentNullException.ThrowIfNull(weather);
        byte[] bytes = NetProtocol.EncodeWeatherMap(weather, weatherSeed);
        CasPutResult put = _cas.Put(bytes, kind: "weather_map");
        return put.Sha256;
    }

    public ulong RecordWeatherAndTime(
        SessionWorldSnapshot world,
        WeatherPreset weather,
        ulong weatherSeed,
        bool hasTimeOfDay,
        double utcHours,
        int dayOfYear,
        uint tick)
    {
        ArgumentNullException.ThrowIfNull(world);
        ArgumentNullException.ThrowIfNull(weather);

        string weatherSha = StoreWeatherPreset(weather, weatherSeed);
        world.RestoredWeatherPreset = weather;
        world.Metadata.WeatherPresetId = weather.Name;
        world.Metadata.WeatherSeed = weatherSeed;
        world.Metadata.WeatherBlobSha256 = weatherSha;
        world.Metadata.HasTimeOfDay = hasTimeOfDay;
        if (hasTimeOfDay)
        {
            world.Metadata.UtcHours = SessionWorldMetadata.SanitizeUtcHours(utcHours);
        }

        world.Metadata.DayOfYear = SessionWorldMetadata.SanitizeDayOfYear(dayOfYear);

        byte[] payload = DeltaJournalCodec.EncodeWeatherAndTimePayload(
            world.Metadata.HasTimeOfDay,
            world.Metadata.UtcHours,
            world.Metadata.DayOfYear,
            world.Metadata.WeatherSeed,
            world.Metadata.WeatherPresetId,
            world.Metadata.WeatherBlobSha256);

        ulong seq = _journal.AppendPayload(tick, DeltaRecordKind.WeatherAndTime, payload, flushToDisk: true);
        world.Metadata.JournalLatestSeq = seq;
        SaveMetadata(world.Metadata);
        return seq;
    }

    public ulong RecordPlacedItem(SessionWorldSnapshot world, PlacedWorldItem item, uint tick)
    {
        ArgumentNullException.ThrowIfNull(world);
        ArgumentNullException.ThrowIfNull(item);
        world.PlacedItems[item.ItemId] = item;
        byte[] payload = DeltaJournalCodec.EncodePlacedItemPayload(item);
        ulong seq = _journal.AppendPayload(tick, DeltaRecordKind.PlacedItemUpsert, payload, flushToDisk: true);
        world.Metadata.JournalLatestSeq = seq;
        return seq;
    }

    public ulong RemovePlacedItem(SessionWorldSnapshot world, ulong itemId, uint tick)
    {
        ArgumentNullException.ThrowIfNull(world);
        world.PlacedItems.Remove(itemId);
        Span<byte> buf = stackalloc byte[DeltaJournalCodec.FrameOverhead + DeltaJournalCodec.PlacedItemRemovePayloadSize];
        ulong seq = _journal.NextSeq;
        if (!DeltaJournalCodec.TryFormatPlacedItemRemoveFrame(buf, seq, tick, itemId, out int written))
        {
            throw new InvalidOperationException("Failed to format PlacedItemRemove frame.");
        }

        _journal.AppendRawFrame(buf[..written], flushToDisk: true);
        world.Metadata.JournalLatestSeq = seq;
        return seq;
    }

    public ulong RecordAirfieldState(SessionWorldSnapshot world, AirfieldSessionState state, uint tick)
    {
        ArgumentNullException.ThrowIfNull(world);
        ArgumentNullException.ThrowIfNull(state);
        world.Airfields[state.AirfieldId] = state;
        byte[] payload = DeltaJournalCodec.EncodeAirfieldStatePayload(state);
        ulong seq = _journal.AppendPayload(tick, DeltaRecordKind.AirfieldStateUpsert, payload, flushToDisk: true);
        world.Metadata.JournalLatestSeq = seq;
        return seq;
    }

    public ulong RecordSortie(SessionWorldSnapshot world, SortieRecord sortie, uint tick)
    {
        ArgumentNullException.ThrowIfNull(world);
        ArgumentNullException.ThrowIfNull(sortie);
        world.Sorties[sortie.SortieId] = sortie;
        byte[] payload = DeltaJournalCodec.EncodeSortiePayload(sortie);
        ulong seq = _journal.AppendPayload(tick, DeltaRecordKind.SortieUpsert, payload, flushToDisk: true);
        world.Metadata.JournalLatestSeq = seq;
        return seq;
    }

    public void SaveCheckpoint(SessionWorldSnapshot world, WeatherPreset? weather = null, uint tick = 0)
    {
        ArgumentNullException.ThrowIfNull(world);
        _journal.Flush();

        if (weather is not null)
        {
            world.RestoredWeatherPreset = weather;
            world.Metadata.WeatherPresetId = weather.Name;
            world.Metadata.WeatherBlobSha256 = StoreWeatherPreset(weather, world.Metadata.WeatherSeed);
        }

        byte[] destructionBytes = SessionSnapshotCodec.EncodeDestructionSnapshot(world.Destruction);
        CasPutResult destructionPut = _cas.Put(destructionBytes, kind: "destruction_snapshot");

        byte[] itemsBytes = SessionSnapshotCodec.EncodeItemsAndSortiesSnapshot(world);
        CasPutResult itemsPut = _cas.Put(itemsBytes, kind: "items_sorties_snapshot");

        ulong appliedSeq = _journal.LastWrittenSeq;
        byte[] markerPayload = DeltaJournalCodec.EncodeCheckpointMarkerPayload(
            destructionPut.Sha256,
            itemsPut.Sha256,
            appliedSeq);
        ulong markerSeq = _journal.AppendPayload(tick, DeltaRecordKind.CheckpointMarker, markerPayload, flushToDisk: true);

        world.Metadata.DestructionSnapshotSha256 = destructionPut.Sha256;
        world.Metadata.ItemsSnapshotSha256 = itemsPut.Sha256;
        world.Metadata.JournalAppliedSeq = appliedSeq;
        world.Metadata.JournalLatestSeq = markerSeq;
        SaveMetadata(world.Metadata);
    }

    public SessionVerifyReport VerifyIntegrity()
    {
        var report = new SessionVerifyReport();
        report.ManifestPresent = HasManifest;
        if (!HasManifest)
        {
            report.Errors.Add("manifest.json is missing.");
        }
        else
        {
            SessionWorldMetadata meta = LoadMetadata();
            if (!string.IsNullOrEmpty(meta.DestructionSnapshotSha256)
                && !_cas.TryGet(meta.DestructionSnapshotSha256, out _, out string? dErr))
            {
                report.Errors.Add(dErr ?? "Missing destruction snapshot.");
            }

            if (!string.IsNullOrEmpty(meta.ItemsSnapshotSha256)
                && !_cas.TryGet(meta.ItemsSnapshotSha256, out _, out string? iErr))
            {
                report.Errors.Add(iErr ?? "Missing items snapshot.");
            }

            if (!string.IsNullOrEmpty(meta.WeatherBlobSha256)
                && !_cas.TryGet(meta.WeatherBlobSha256, out _, out string? wErr))
            {
                report.Errors.Add(wErr ?? "Missing weather snapshot.");
            }
        }

        CasVerificationResult casResult = _cas.VerifyAll();
        report.VerifiedCasChunks = casResult.VerifiedChunks;
        report.Errors.AddRange(casResult.Errors);

        try
        {
            DeltaJournalReplayResult replay = _journal.Replay(null, repairTruncatedTail: false);
            report.JournalRecords = replay.RecordsReplayed;
            report.JournalTruncatedTailBytes = replay.TruncatedTailBytes;
        }
        catch (Exception ex)
        {
            report.Errors.Add(ex.Message);
        }

        return report;
    }

    public BackupManifest BackupTo(string destinationDirectory)
    {
        if (string.IsNullOrWhiteSpace(destinationDirectory))
        {
            throw new ArgumentException("Backup destination must be non-empty.", nameof(destinationDirectory));
        }

        _journal.CloseStream();
        string fullDest = Path.GetFullPath(destinationDirectory);
        string staging = fullDest + ".staging." + Guid.NewGuid().ToString("N");
        if (Directory.Exists(staging))
        {
            Directory.Delete(staging, recursive: true);
        }

        try
        {
            SessionFileIo.CopyDirectoryRecursive(_rootDir, staging);
            SessionWorldMetadata meta = LoadMetadata();
            var manifest = new BackupManifest
            {
                SessionId = meta.SessionId,
                TheatreId = meta.TheatreId,
                CreatedUtcIso = DateTimeOffset.UtcNow.ToString("O"),
            };

            string[] files = Directory.GetFiles(staging, "*", SearchOption.AllDirectories);
            Array.Sort(files, StringComparer.Ordinal);
            for (int i = 0; i < files.Length; i++)
            {
                string file = files[i];
                string rel = Path.GetRelativePath(staging, file).Replace('\\', '/');
                byte[] bytes = File.ReadAllBytes(file);
                manifest.Files.Add(new BackupFileRecord
                {
                    RelativePath = rel,
                    Sha256 = CasChunkStore.ComputeSha256Hex(bytes),
                    ByteLength = bytes.Length,
                });
            }

            string backupManifestJson = JsonSerializer.Serialize(manifest, JsonOptions);
            SessionFileIo.WriteTextAtomic(Path.Combine(staging, "backup-manifest.json"), backupManifestJson);

            if (Directory.Exists(fullDest))
            {
                Directory.Delete(fullDest, recursive: true);
            }

            Directory.Move(staging, fullDest);
            return manifest;
        }
        catch
        {
            if (Directory.Exists(staging))
            {
                Directory.Delete(staging, recursive: true);
            }

            throw;
        }
    }

    public static void RestoreFrom(string backupDirectory, string destinationSessionDirectory)
    {
        if (string.IsNullOrWhiteSpace(backupDirectory))
        {
            throw new ArgumentException("Backup directory must be non-empty.", nameof(backupDirectory));
        }

        if (string.IsNullOrWhiteSpace(destinationSessionDirectory))
        {
            throw new ArgumentException("Destination directory must be non-empty.", nameof(destinationSessionDirectory));
        }

        string fullBackup = Path.GetFullPath(backupDirectory);
        string backupManifestPath = Path.Combine(fullBackup, "backup-manifest.json");
        if (!File.Exists(backupManifestPath))
        {
            throw new FileNotFoundException("Backup is missing backup-manifest.json.", backupManifestPath);
        }

        BackupManifest? manifest = JsonSerializer.Deserialize<BackupManifest>(
            File.ReadAllText(backupManifestPath, Encoding.UTF8), JsonOptions);
        if (manifest is null)
        {
            throw new InvalidDataException("Could not parse backup-manifest.json.");
        }

        for (int i = 0; i < manifest.Files.Count; i++)
        {
            BackupFileRecord rec = manifest.Files[i];
            string srcPath = Path.Combine(fullBackup, rec.RelativePath.Replace('/', Path.DirectorySeparatorChar));
            if (!File.Exists(srcPath))
            {
                throw new InvalidDataException($"Backup missing file '{rec.RelativePath}'.");
            }

            byte[] bytes = File.ReadAllBytes(srcPath);
            if (bytes.LongLength != rec.ByteLength)
            {
                throw new InvalidDataException($"Backup file '{rec.RelativePath}' size mismatch.");
            }

            string actual = CasChunkStore.ComputeSha256Hex(bytes);
            if (!string.Equals(actual, rec.Sha256, StringComparison.Ordinal))
            {
                throw new InvalidDataException($"Backup file '{rec.RelativePath}' SHA-256 mismatch.");
            }
        }

        string fullDest = Path.GetFullPath(destinationSessionDirectory);
        string staging = fullDest + ".restore." + Guid.NewGuid().ToString("N");
        if (Directory.Exists(staging))
        {
            Directory.Delete(staging, recursive: true);
        }

        try
        {
            for (int i = 0; i < manifest.Files.Count; i++)
            {
                BackupFileRecord rec = manifest.Files[i];
                string relOs = rec.RelativePath.Replace('/', Path.DirectorySeparatorChar);
                string srcPath = Path.Combine(fullBackup, relOs);
                string dstPath = Path.Combine(staging, relOs);
                string? parent = Path.GetDirectoryName(dstPath);
                if (!string.IsNullOrEmpty(parent))
                {
                    Directory.CreateDirectory(parent);
                }

                File.Copy(srcPath, dstPath, overwrite: true);
            }

            using (var verifyStore = new SessionWorldStore(staging))
            {
                SessionVerifyReport report = verifyStore.VerifyIntegrity();
                if (!report.IsValid)
                {
                    throw new InvalidDataException(
                        "Restored session failed integrity verification: " + string.Join("; ", report.Errors));
                }
            }

            if (Directory.Exists(fullDest))
            {
                Directory.Delete(fullDest, recursive: true);
            }

            Directory.Move(staging, fullDest);
        }
        catch
        {
            if (Directory.Exists(staging))
            {
                Directory.Delete(staging, recursive: true);
            }

            throw;
        }
    }

    private void ApplyJournalFrame(SessionWorldSnapshot snapshot, in ParsedDeltaFrame frame)
    {
        switch (frame.Kind)
        {
            case DeltaRecordKind.BuildingDamage:
                if (DeltaJournalCodec.TryDecodeBuildingDamage(
                        frame.Payload,
                        out int cx, out int cy, out ulong cid,
                        out ushort hp, out ushort maxHp, out BuildingDamageFlags flags,
                        out byte subSector, out uint rev, out uint fireTick))
                {
                    snapshot.Destruction.ApplyPersistentBuildingDelta(
                        cx, cy, cid, hp, maxHp, flags, subSector, rev, fireTick);
                }
                break;

            case DeltaRecordKind.RazedSector:
                if (DeltaJournalCodec.TryDecodeRazedSector(
                        frame.Payload, out int rcx, out int rcy, out uint rRev, out RazedSectorMask mask))
                {
                    snapshot.Destruction.ApplyPersistentRazedSector(rcx, rcy, rRev, in mask);
                }
                break;

            case DeltaRecordKind.LandmarkDamage:
                if (DeltaJournalCodec.TryDecodeLandmarkDamage(
                        frame.Payload, out ulong lmKey, out ushort lmHp, out ushort lmMaxHp,
                        out BuildingDamageFlags lmFlags, out uint lmRev, out uint lmFireTick))
                {
                    snapshot.Destruction.ApplyPersistentLandmarkDelta(
                        lmKey, lmHp, lmMaxHp, lmFlags, lmRev, lmFireTick);
                }
                break;

            case DeltaRecordKind.WeatherAndTime:
                if (DeltaJournalCodec.TryDecodeWeatherAndTimePayload(
                        frame.Payload, out bool hasTime, out double utcHours, out int dayOfYear,
                        out ulong wxSeed, out string presetId, out string wxSha))
                {
                    snapshot.Metadata.HasTimeOfDay = hasTime;
                    snapshot.Metadata.UtcHours = utcHours;
                    snapshot.Metadata.DayOfYear = dayOfYear;
                    snapshot.Metadata.WeatherSeed = wxSeed;
                    snapshot.Metadata.WeatherPresetId = presetId;
                    snapshot.Metadata.WeatherBlobSha256 = wxSha;
                    if (!string.IsNullOrEmpty(wxSha)
                        && _cas.TryGet(wxSha, out byte[] wxBlob, out _)
                        && NetProtocol.TryDecodeWeatherMap(wxBlob, out NetWeatherMap wxMap))
                    {
                        snapshot.RestoredWeatherPreset = wxMap.ToPreset();
                    }
                }
                break;

            case DeltaRecordKind.PlacedItemUpsert:
                if (DeltaJournalCodec.TryDecodePlacedItemPayload(frame.Payload, out PlacedWorldItem item))
                {
                    snapshot.PlacedItems[item.ItemId] = item;
                }
                break;

            case DeltaRecordKind.PlacedItemRemove:
                if (frame.Payload.Length == DeltaJournalCodec.PlacedItemRemovePayloadSize)
                {
                    ulong removeId = BinaryPrimitives.ReadUInt64LittleEndian(frame.Payload);
                    snapshot.PlacedItems.Remove(removeId);
                }
                break;

            case DeltaRecordKind.AirfieldStateUpsert:
                if (DeltaJournalCodec.TryDecodeAirfieldStatePayload(frame.Payload, out AirfieldSessionState af))
                {
                    snapshot.Airfields[af.AirfieldId] = af;
                }
                break;

            case DeltaRecordKind.SortieUpsert:
                if (DeltaJournalCodec.TryDecodeSortiePayload(frame.Payload, out SortieRecord sortie))
                {
                    snapshot.Sorties[sortie.SortieId] = sortie;
                }
                break;

            case DeltaRecordKind.CheckpointMarker:
                break;
        }
    }

    public void Dispose()
    {
        _journal.Dispose();
    }
}
