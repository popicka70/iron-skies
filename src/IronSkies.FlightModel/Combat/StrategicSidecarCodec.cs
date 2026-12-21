using System;
using System.Buffers.Binary;

namespace IronSkies.FlightModel.Combat;

/// <summary>One canonical-ID to hazard-profile mapping row inside an <c>ISSP</c> v1 sidecar.</summary>
public readonly record struct StrategicSidecarEntry(
    ulong CanonicalId,
    ushort ProfileIndex,
    ushort Flags);

/// <summary>
/// Compact zero-rebuild binary sidecar codec (<c>ISSP</c> v1) mapping existing <c>ISST</c> v2
/// canonical <c>StructureCell</c> IDs to <see cref="HazardPropertyProfile"/> indices (ADR-0037).
/// Entries are sorted ascending by <see cref="StrategicSidecarEntry.CanonicalId"/> for
/// <c>O(log N)</c> zero-allocation binary lookup.
/// </summary>
public sealed class StrategicSidecarTable
{
    private readonly uint _regionHash;
    private readonly ushort _flags;
    private readonly StrategicSidecarEntry[] _entries;

    public StrategicSidecarTable(uint regionHash, ushort flags, StrategicSidecarEntry[] sortedEntries)
    {
        ArgumentNullException.ThrowIfNull(sortedEntries);
        _regionHash = regionHash;
        _flags = flags;
        _entries = sortedEntries;
    }

    public uint RegionHash => _regionHash;
    public ushort Flags => _flags;
    public int Count => _entries.Length;
    public ReadOnlySpan<StrategicSidecarEntry> Entries => _entries;

    public bool TryLookup(ulong canonicalId, out ushort profileIndex, out ushort flags)
    {
        int lo = 0;
        int hi = _entries.Length - 1;
        while (lo <= hi)
        {
            int mid = lo + ((hi - lo) >> 1);
            ulong id = _entries[mid].CanonicalId;
            if (id == canonicalId)
            {
                profileIndex = _entries[mid].ProfileIndex;
                flags = _entries[mid].Flags;
                return true;
            }

            if (id < canonicalId)
            {
                lo = mid + 1;
            }
            else
            {
                hi = mid - 1;
            }
        }

        profileIndex = 0;
        flags = 0;
        return false;
    }
}

/// <summary>Encoder and decoder for the <c>ISSP</c> v1 strategic sidecar format.</summary>
public static class StrategicSidecarCodec
{
    public const uint MagicIssp = 0x50535349u; // ASCII "ISSP" little-endian
    public const ushort FormatVersion = 1;
    public const int HeaderSize = 20;
    public const int EntrySize = 12;

    private static readonly uint[] CrcTable = BuildCrcTable();

    public static int GetEncodedSize(int entryCount) => HeaderSize + entryCount * EntrySize;

    /// <summary>
    /// Encodes entries sorted ascending by <c>CanonicalId</c> into <paramref name="destination"/>
    /// with an IEEE CRC-32 payload checksum.
    /// </summary>
    public static int Encode(
        uint regionHash,
        ushort flags,
        ReadOnlySpan<StrategicSidecarEntry> entries,
        Span<byte> destination)
    {
        int totalSize = GetEncodedSize(entries.Length);
        if (destination.Length < totalSize)
        {
            throw new ArgumentException($"Destination must be at least {totalSize} bytes.", nameof(destination));
        }

        // Copy and sort entries ascending by CanonicalId without mutating caller span.
        var sorted = new StrategicSidecarEntry[entries.Length];
        entries.CopyTo(sorted);
        Array.Sort(sorted, static (a, b) => a.CanonicalId.CompareTo(b.CanonicalId));

        int offset = HeaderSize;
        for (int i = 0; i < sorted.Length; i++)
        {
            BinaryPrimitives.WriteUInt64LittleEndian(destination.Slice(offset), sorted[i].CanonicalId);
            BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(offset + 8), sorted[i].ProfileIndex);
            BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(offset + 10), sorted[i].Flags);
            offset += EntrySize;
        }

        uint crc = ComputeCrc32(destination.Slice(HeaderSize, sorted.Length * EntrySize));
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(0), MagicIssp);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(4), FormatVersion);
        BinaryPrimitives.WriteUInt16LittleEndian(destination.Slice(6), flags);
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(8), regionHash);
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(12), (uint)sorted.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(destination.Slice(16), crc);
        return totalSize;
    }

    public static bool TryDecode(ReadOnlySpan<byte> source, out StrategicSidecarTable? table)
    {
        table = null;
        if (source.Length < HeaderSize)
        {
            return false;
        }

        uint magic = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(0));
        ushort version = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(4));
        ushort flags = BinaryPrimitives.ReadUInt16LittleEndian(source.Slice(6));
        uint regionHash = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(8));
        uint count = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(12));
        uint expectedCrc = BinaryPrimitives.ReadUInt32LittleEndian(source.Slice(16));

        if (magic != MagicIssp || version != FormatVersion)
        {
            return false;
        }

        long payloadBytes = (long)count * EntrySize;
        if (payloadBytes < 0 || HeaderSize + payloadBytes != source.Length)
        {
            return false;
        }

        ReadOnlySpan<byte> payload = source.Slice(HeaderSize, (int)payloadBytes);
        if (ComputeCrc32(payload) != expectedCrc)
        {
            return false;
        }

        var entries = new StrategicSidecarEntry[count];
        int offset = 0;
        ulong prevId = 0UL;
        for (int i = 0; i < entries.Length; i++)
        {
            ulong id = BinaryPrimitives.ReadUInt64LittleEndian(payload.Slice(offset));
            ushort profileIdx = BinaryPrimitives.ReadUInt16LittleEndian(payload.Slice(offset + 8));
            ushort entryFlags = BinaryPrimitives.ReadUInt16LittleEndian(payload.Slice(offset + 10));
            offset += EntrySize;

            if (i > 0 && id < prevId)
            {
                return false;
            }

            prevId = id;
            entries[i] = new StrategicSidecarEntry(id, profileIdx, entryFlags);
        }

        table = new StrategicSidecarTable(regionHash, flags, entries);
        return true;
    }

    public static uint ComputeCrc32(ReadOnlySpan<byte> data)
    {
        uint crc = 0xFFFF_FFFFu;
        for (int i = 0; i < data.Length; i++)
        {
            crc = CrcTable[(crc ^ data[i]) & 0xFFu] ^ (crc >> 8);
        }

        return ~crc;
    }

    private static uint[] BuildCrcTable()
    {
        var tbl = new uint[256];
        for (uint i = 0; i < 256; i++)
        {
            uint c = i;
            for (int bit = 0; bit < 8; bit++)
            {
                c = (c & 1u) != 0 ? (0xEDB8_8320u ^ (c >> 1)) : (c >> 1);
            }

            tbl[i] = c;
        }

        return tbl;
    }
}
