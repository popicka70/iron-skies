using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Net;

/// <summary>Decoded <see cref="DestructionNetProtocol.TypeStructCellDelta"/> (type 18) message.</summary>
public readonly struct NetStructureCellDelta
{
    public int CellX { get; init; }
    public int CellY { get; init; }
    public uint FromRev { get; init; }
    public uint ToRev { get; init; }
    public bool HasRazedMask { get; init; }
    public RazedSectorMask RazedMask { get; init; }
    public BuildingWireEntry[] Entries { get; init; }
}

/// <summary>Decoded <see cref="DestructionNetProtocol.TypeStructCellFull"/> (type 19) chunk.</summary>
public readonly struct NetStructureCellFullChunk
{
    public int CellX { get; init; }
    public int CellY { get; init; }
    public uint ToRev { get; init; }
    public byte ChunkIndex { get; init; }
    public byte ChunkCount { get; init; }
    public bool HasRazedMask { get; init; }
    public RazedSectorMask RazedMask { get; init; }
    public BuildingWireEntry[] Entries { get; init; }
}

/// <summary>Decoded <see cref="DestructionNetProtocol.TypeStructBlockSummary"/> (type 20) message.</summary>
public readonly struct NetStructureBlockSummary
{
    public int BlockX { get; init; }
    public int BlockY { get; init; }
    public uint BlockRev { get; init; }
    public byte GridSize { get; init; }
    public byte[] DamageGrid { get; init; }
    public BuildingWireEntry[] DestroyedTowers { get; init; }
}

/// <summary>Decoded <see cref="DestructionNetProtocol.TypeStructLandmarks"/> (type 21) chunk.</summary>
public readonly struct NetStructureLandmarksChunk
{
    public uint LandmarkRev { get; init; }
    public byte ChunkIndex { get; init; }
    public byte ChunkCount { get; init; }
    public bool IsFullSnapshot { get; init; }
    public BuildingWireEntry[] Entries { get; init; }
}

/// <summary>Single 2 km cell acknowledgement entry inside <see cref="NetStructureAck"/>.</summary>
public readonly record struct NetStructureCellAck(int CellX, int CellY, uint AckedRev);

/// <summary>Single 8 km L2 block acknowledgement entry inside <see cref="NetStructureAck"/>.</summary>
public readonly record struct NetStructureBlockAck(int BlockX, int BlockY, uint AckedRev);

/// <summary>Decoded <see cref="DestructionNetProtocol.TypeStructAck"/> (type 22) message.</summary>
public readonly struct NetStructureAck
{
    public bool HasLandmarkRev { get; init; }
    public uint LandmarkRev { get; init; }
    public NetStructureCellAck[] Cells { get; init; }
    public NetStructureBlockAck[] Blocks { get; init; }
}

/// <summary>Decoded <see cref="DestructionNetProtocol.TypeStructDetonation"/> (type 23) cosmetic event.</summary>
public readonly struct NetStructureDetonation
{
    public Vec3 Position { get; init; }
    public float DamageRadiusM { get; init; }
    public float ExplosiveMassKg { get; init; }
    public bool IsEcef { get; init; }
}

/// <summary>Decoded <see cref="DestructionNetProtocol.TypeStructCompat"/> (type 24) handshake message.</summary>
public readonly struct NetStructureCompat
{
    public byte ProtocolVersion { get; init; }
    public ulong SourcePinFingerprint { get; init; }
    public ushort RegionCount { get; init; }
    public ushort MaxTrackedPerCell { get; init; }

    public bool IsVersionCompatible => ProtocolVersion == DestructionNetProtocol.ProtocolVersion;
}

/// <summary>
/// Engine-free wire codec for destructible buildings and landmarks (spec 0022 D3.1,
/// ADR-0016). Allocates message types <c>18..24</c> after <see cref="NetProtocol"/>
/// (<c>1..14</c>) and <see cref="GlobeNetProtocol"/> (<c>15..17</c>), keeping every
/// legacy message layout byte-identical.
///
/// <para>Every encoded packet is strictly <c>&lt;= 1,100</c> bytes (below the 1,200 B MTU
/// so ENet never fragments it). Generic OSM building IDs use sorted unsigned LEB128
/// delta-varint encoding over <see cref="StructureIdentity.CompactOsmId"/> + 1-byte
/// <see cref="BuildingDamageFlags"/>; P9 procedural-fill IDs travel in a separate sorted
/// section.</para>
/// </summary>
public static class DestructionNetProtocol
{
    public const byte ProtocolVersion = 1;
    public const int MaxPacketBytes = 1100;

    /// <summary>Dedicated ENet channel for unreliable destruction state sync (types 18..23).</summary>
    public const int DestructionChannel = 2;

    /// <summary>AuthFailed reason code when client/server destruction protocol versions differ.</summary>
    public const byte IncompatibleVersionReason = 5;

    public const byte TypeStructCellDelta = 18;
    public const byte TypeStructCellFull = 19;
    public const byte TypeStructBlockSummary = 20;
    public const byte TypeStructLandmarks = 21;
    public const byte TypeStructAck = 22;
    public const byte TypeStructDetonation = 23;
    public const byte TypeStructCompat = 24;

    public const int MaxFullChunks = 64;
    public const int MaxEntriesPerPacket = 1024;
    public const int MaxAckCells = 56;
    public const int MaxAckBlocks = 24;
    public const int DetonationPacketSize = 35;
    public const int CompatPacketSize = 14;

    private const byte FlagHasRazedMask = 1 << 0;
    private const byte FlagHasLandmarkRev = 1 << 0;
    private const byte FlagFullLandmarkSnapshot = 1 << 0;
    private const byte FlagDetonationEcef = 1 << 0;

    private const int CellDeltaBaseHeader = 19; // type(1)+ver(1)+cx(4)+cy(4)+from(4)+to(4)+flags(1)
    private const int CellFullBaseHeader = 17;  // type(1)+ver(1)+cx(4)+cy(4)+to(4)+idx(1)+cnt(1)+flags(1)
    private const int BlockSummaryHeader = 15;  // type(1)+ver(1)+bx(4)+by(4)+rev(4)+gridSize(1)
    private const int LandmarkHeader = 9;       // type(1)+ver(1)+rev(4)+idx(1)+cnt(1)+flags(1)

    public static bool IsDestructionChannelMessage(byte messageType) =>
        messageType is >= TypeStructCellDelta and <= TypeStructDetonation;

    public static bool IsDestructionMessage(byte messageType) =>
        messageType is >= TypeStructCellDelta and <= TypeStructCompat;

    // ------------------------------------------------------------------ Type 18: CellDelta

    /// <summary>
    /// Encodes a single-packet <see cref="TypeStructCellDelta"/> (type 18).
    /// Returns <see langword="false"/> if the encoded payload would exceed <see cref="MaxPacketBytes"/>
    /// (caller should fall back to chunked <see cref="EncodeCellFullChunks"/>).
    /// Duplicate building IDs in <paramref name="entries"/> are collapsed (last entry wins).
    /// </summary>
    public static bool TryEncodeCellDelta(
        int cellX,
        int cellY,
        uint fromRev,
        uint toRev,
        bool hasRazedMask,
        in RazedSectorMask razedMask,
        ReadOnlySpan<BuildingWireEntry> entries,
        out byte[] packet)
    {
        packet = Array.Empty<byte>();
        if (toRev == 0 || fromRev > toRev)
        {
            return false;
        }

        SplitAndSortEntries(entries, out List<BuildingWireEntry> osm, out List<BuildingWireEntry> proc);

        int headerSize = CellDeltaBaseHeader + (hasRazedMask ? RazedSectorMask.ByteSize : 0);
        int payloadSize = MeasureBuildingSection(osm, 0, osm.Count, proc, 0, proc.Count);
        int totalSize = headerSize + payloadSize;
        if (totalSize > MaxPacketBytes)
        {
            return false;
        }

        byte[] data = new byte[totalSize];
        Span<byte> span = data;
        span[0] = TypeStructCellDelta;
        span[1] = ProtocolVersion;
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(2), cellX);
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(6), cellY);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(10), fromRev);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(14), toRev);
        span[18] = hasRazedMask ? FlagHasRazedMask : (byte)0;

        int offset = CellDeltaBaseHeader;
        if (hasRazedMask)
        {
            razedMask.WriteTo(span.Slice(offset, RazedSectorMask.ByteSize));
            offset += RazedSectorMask.ByteSize;
        }

        WriteBuildingSection(span, ref offset, osm, 0, osm.Count, proc, 0, proc.Count);
        packet = data;
        return true;
    }

    public static bool TryDecodeCellDelta(ReadOnlySpan<byte> data, out NetStructureCellDelta delta)
    {
        delta = default;
        if (data.Length < CellDeltaBaseHeader || data.Length > MaxPacketBytes)
        {
            return false;
        }

        if (data[0] != TypeStructCellDelta || data[1] != ProtocolVersion)
        {
            return false;
        }

        int cellX = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(2));
        int cellY = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(6));
        uint fromRev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(10));
        uint toRev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(14));
        byte flags = data[18];
        if (toRev == 0 || fromRev > toRev || (flags & ~FlagHasRazedMask) != 0)
        {
            return false;
        }

        int offset = CellDeltaBaseHeader;
        bool hasMask = (flags & FlagHasRazedMask) != 0;
        RazedSectorMask mask = default;
        if (hasMask)
        {
            if (data.Length - offset < RazedSectorMask.ByteSize)
            {
                return false;
            }

            mask = RazedSectorMask.ReadFrom(data.Slice(offset, RazedSectorMask.ByteSize));
            offset += RazedSectorMask.ByteSize;
        }

        if (!TryReadBuildingSection(data, ref offset, out BuildingWireEntry[] entries)
            || offset != data.Length)
        {
            return false;
        }

        delta = new NetStructureCellDelta
        {
            CellX = cellX,
            CellY = cellY,
            FromRev = fromRev,
            ToRev = toRev,
            HasRazedMask = hasMask,
            RazedMask = mask,
            Entries = entries,
        };
        return true;
    }

    // ------------------------------------------------------------------ Type 19: CellFull (chunked)

    /// <summary>
    /// Encodes a full 2 km cell snapshot as one or more <see cref="TypeStructCellFull"/>
    /// (type 19) chunks, guaranteeing every chunk is <c>&lt;= 1,100</c> bytes.
    /// Chunk 0 carries <paramref name="razedMask"/> when non-empty.
    /// </summary>
    public static byte[][] EncodeCellFullChunks(
        int cellX,
        int cellY,
        uint toRev,
        in RazedSectorMask razedMask,
        ReadOnlySpan<BuildingWireEntry> entries)
    {
        if (toRev == 0)
        {
            throw new ArgumentOutOfRangeException(nameof(toRev), "Revision must be >= 1.");
        }

        SplitAndSortEntries(entries, out List<BuildingWireEntry> osm, out List<BuildingWireEntry> proc);
        bool hasMask = !razedMask.IsEmpty;

        var slices = new List<(int OsmStart, int OsmCount, int ProcStart, int ProcCount)>(4);
        int osmPos = 0;
        int procPos = 0;

        while (true)
        {
            bool isFirst = slices.Count == 0;
            int headerSize = CellFullBaseHeader + (isFirst && hasMask ? RazedSectorMask.ByteSize : 0);
            int maxSectionBytes = MaxPacketBytes - headerSize;

            int osmStart = osmPos;
            int osmTake = 0;
            int procStart = procPos;
            int procTake = 0;

            // Reserve 2 bytes for varint(osmCount) + varint(procCount) baseline, then grow accurately.
            int osmBodyBytes = 0;
            ulong prevCompact = 0;
            while (osmPos < osm.Count)
            {
                ulong compact = StructureIdentity.CompactOsmId(osm[osmPos].Id);
                ulong delta = osmTake == 0 ? compact : compact - prevCompact;
                int entrySize = VarIntSize(delta) + 1;
                int candidateSection = VarIntSize((ulong)(osmTake + 1)) + osmBodyBytes + entrySize + 1;
                if (candidateSection > maxSectionBytes)
                {
                    break;
                }

                osmBodyBytes += entrySize;
                prevCompact = compact;
                osmTake++;
                osmPos++;
            }

            int osmSectionSize = VarIntSize((ulong)osmTake) + osmBodyBytes;
            int procBodyBytes = 0;
            while (procPos < proc.Count)
            {
                int candidateSection = osmSectionSize + VarIntSize((ulong)(procTake + 1)) + procBodyBytes + 9;
                if (candidateSection > maxSectionBytes)
                {
                    break;
                }

                procBodyBytes += 9;
                procTake++;
                procPos++;
            }

            slices.Add((osmStart, osmTake, procStart, procTake));
            if (osmPos >= osm.Count && procPos >= proc.Count)
            {
                break;
            }

            if (osmTake == 0 && procTake == 0)
            {
                throw new InvalidOperationException("Unable to fit building entry into MTU chunk.");
            }

            if (slices.Count >= MaxFullChunks)
            {
                throw new InvalidOperationException(
                    $"Cell snapshot exceeded maximum chunk count ({MaxFullChunks}).");
            }
        }

        byte chunkCount = (byte)slices.Count;
        var packets = new byte[chunkCount][];
        for (int i = 0; i < chunkCount; i++)
        {
            var s = slices[i];
            bool includeMask = i == 0 && hasMask;
            int headerSize = CellFullBaseHeader + (includeMask ? RazedSectorMask.ByteSize : 0);
            int sectionSize = MeasureBuildingSection(osm, s.OsmStart, s.OsmCount, proc, s.ProcStart, s.ProcCount);
            byte[] data = new byte[headerSize + sectionSize];
            Span<byte> span = data;
            span[0] = TypeStructCellFull;
            span[1] = ProtocolVersion;
            BinaryPrimitives.WriteInt32LittleEndian(span.Slice(2), cellX);
            BinaryPrimitives.WriteInt32LittleEndian(span.Slice(6), cellY);
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(10), toRev);
            span[14] = (byte)i;
            span[15] = chunkCount;
            span[16] = includeMask ? FlagHasRazedMask : (byte)0;

            int offset = CellFullBaseHeader;
            if (includeMask)
            {
                razedMask.WriteTo(span.Slice(offset, RazedSectorMask.ByteSize));
                offset += RazedSectorMask.ByteSize;
            }

            WriteBuildingSection(span, ref offset, osm, s.OsmStart, s.OsmCount, proc, s.ProcStart, s.ProcCount);
            packets[i] = data;
        }

        return packets;
    }

    public static bool TryDecodeCellFullChunk(ReadOnlySpan<byte> data, out NetStructureCellFullChunk chunk)
    {
        chunk = default;
        if (data.Length < CellFullBaseHeader || data.Length > MaxPacketBytes)
        {
            return false;
        }

        if (data[0] != TypeStructCellFull || data[1] != ProtocolVersion)
        {
            return false;
        }

        int cellX = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(2));
        int cellY = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(6));
        uint toRev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(10));
        byte chunkIndex = data[14];
        byte chunkCount = data[15];
        byte flags = data[16];

        if (toRev == 0
            || chunkCount == 0
            || chunkCount > MaxFullChunks
            || chunkIndex >= chunkCount
            || (flags & ~FlagHasRazedMask) != 0)
        {
            return false;
        }

        bool hasMask = (flags & FlagHasRazedMask) != 0;
        if (hasMask && chunkIndex != 0)
        {
            return false;
        }

        int offset = CellFullBaseHeader;
        RazedSectorMask mask = default;
        if (hasMask)
        {
            if (data.Length - offset < RazedSectorMask.ByteSize)
            {
                return false;
            }

            mask = RazedSectorMask.ReadFrom(data.Slice(offset, RazedSectorMask.ByteSize));
            offset += RazedSectorMask.ByteSize;
        }

        if (!TryReadBuildingSection(data, ref offset, out BuildingWireEntry[] entries)
            || offset != data.Length)
        {
            return false;
        }

        chunk = new NetStructureCellFullChunk
        {
            CellX = cellX,
            CellY = cellY,
            ToRev = toRev,
            ChunkIndex = chunkIndex,
            ChunkCount = chunkCount,
            HasRazedMask = hasMask,
            RazedMask = mask,
            Entries = entries,
        };
        return true;
    }

    // ------------------------------------------------------------------ Type 20: BlockSummary

    /// <summary>
    /// Encodes an 8 km L2 block damage summary (<see cref="TypeStructBlockSummary"/>, type 20)
    /// containing an <c>8×8</c> (64 B) or <c>16×16</c> (256 B) damage intensity grid plus
    /// sorted delta-varint destroyed church tower IDs, strictly <c>&lt;= 1,100</c> bytes.
    /// </summary>
    public static byte[] EncodeBlockSummary(
        int blockX,
        int blockY,
        uint blockRev,
        byte gridSize,
        ReadOnlySpan<byte> damageGrid,
        ReadOnlySpan<BuildingWireEntry> destroyedTowers)
    {
        if (blockRev == 0)
        {
            throw new ArgumentOutOfRangeException(nameof(blockRev), "Block revision must be >= 1.");
        }

        if (gridSize != 8 && gridSize != 16)
        {
            throw new ArgumentOutOfRangeException(nameof(gridSize), "GridSize must be 8 or 16.");
        }

        int gridBytes = gridSize * gridSize;
        if (damageGrid.Length != gridBytes)
        {
            throw new ArgumentException($"damageGrid must be exactly {gridBytes} bytes.", nameof(damageGrid));
        }

        // Collect unique church towers sorted ascending by CompactOsmId.
        var towers = new List<BuildingWireEntry>(destroyedTowers.Length);
        for (int i = 0; i < destroyedTowers.Length; i++)
        {
            BuildingWireEntry e = destroyedTowers[i];
            if (StructureIdentity.IsChurchTower(e.Id))
            {
                towers.Add(e);
            }
        }

        SortAndDedupLastWins(towers, static e => StructureIdentity.CompactOsmId(e.Id));

        int baseBytes = BlockSummaryHeader + gridBytes;
        int maxTowerSection = MaxPacketBytes - baseBytes;

        int towerCount = 0;
        int towerBodyBytes = 0;
        ulong prevCompact = 0;
        for (int i = 0; i < towers.Count; i++)
        {
            ulong compact = StructureIdentity.CompactOsmId(towers[i].Id);
            ulong delta = towerCount == 0 ? compact : compact - prevCompact;
            int entryBytes = VarIntSize(delta) + 1;
            if (VarIntSize((ulong)(towerCount + 1)) + towerBodyBytes + entryBytes > maxTowerSection)
            {
                break;
            }

            towerBodyBytes += entryBytes;
            prevCompact = compact;
            towerCount++;
        }

        int totalBytes = baseBytes + VarIntSize((ulong)towerCount) + towerBodyBytes;
        byte[] data = new byte[totalBytes];
        Span<byte> span = data;
        span[0] = TypeStructBlockSummary;
        span[1] = ProtocolVersion;
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(2), blockX);
        BinaryPrimitives.WriteInt32LittleEndian(span.Slice(6), blockY);
        BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(10), blockRev);
        span[14] = gridSize;
        damageGrid.CopyTo(span.Slice(BlockSummaryHeader, gridBytes));

        int offset = baseBytes;
        WriteVarInt(span, ref offset, (ulong)towerCount);
        prevCompact = 0;
        for (int i = 0; i < towerCount; i++)
        {
            ulong compact = StructureIdentity.CompactOsmId(towers[i].Id);
            ulong delta = i == 0 ? compact : compact - prevCompact;
            WriteVarInt(span, ref offset, delta);
            span[offset++] = towers[i].Flags.Raw;
            prevCompact = compact;
        }

        return data;
    }

    public static bool TryDecodeBlockSummary(ReadOnlySpan<byte> data, out NetStructureBlockSummary summary)
    {
        summary = default;
        if (data.Length < BlockSummaryHeader || data.Length > MaxPacketBytes)
        {
            return false;
        }

        if (data[0] != TypeStructBlockSummary || data[1] != ProtocolVersion)
        {
            return false;
        }

        int blockX = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(2));
        int blockY = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(6));
        uint blockRev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(10));
        byte gridSize = data[14];
        if (blockRev == 0 || (gridSize != 8 && gridSize != 16))
        {
            return false;
        }

        int gridBytes = gridSize * gridSize;
        int offset = BlockSummaryHeader;
        if (data.Length - offset < gridBytes)
        {
            return false;
        }

        byte[] grid = data.Slice(offset, gridBytes).ToArray();
        offset += gridBytes;

        if (!TryReadVarInt(data, ref offset, out ulong towerCountU64) || towerCountU64 > MaxEntriesPerPacket)
        {
            return false;
        }

        int towerCount = (int)towerCountU64;
        var towers = towerCount == 0 ? Array.Empty<BuildingWireEntry>() : new BuildingWireEntry[towerCount];
        ulong prevCompact = 0;
        for (int i = 0; i < towerCount; i++)
        {
            if (!TryReadVarInt(data, ref offset, out ulong delta) || offset >= data.Length)
            {
                return false;
            }

            if (i > 0 && delta == 0)
            {
                return false;
            }

            ulong compact = i == 0 ? delta : prevCompact + delta;
            if (i > 0 && compact < prevCompact)
            {
                return false;
            }

            // CompactOsmId low bit must be 1 for church towers, and top 2 bits must be 0 so
            // ExpandOsmId does not overflow into bit 63 (ProceduralBit).
            if ((compact & 1UL) == 0 || (compact >> 61) != 0)
            {
                return false;
            }

            ulong id = StructureIdentity.ExpandOsmId(compact);
            byte rawFlags = data[offset++];
            towers[i] = new BuildingWireEntry(id, new BuildingDamageFlags(rawFlags));
            prevCompact = compact;
        }

        if (offset != data.Length)
        {
            return false;
        }

        summary = new NetStructureBlockSummary
        {
            BlockX = blockX,
            BlockY = blockY,
            BlockRev = blockRev,
            GridSize = gridSize,
            DamageGrid = grid,
            DestroyedTowers = towers,
        };
        return true;
    }

    // ------------------------------------------------------------------ Type 21: Landmarks (chunked)

    /// <summary>
    /// Encodes damaged landmark entries as one or more <see cref="TypeStructLandmarks"/>
    /// (type 21) chunks, strictly <c>&lt;= 1,100</c> bytes per chunk.
    /// </summary>
    public static byte[][] EncodeLandmarkChunks(
        uint landmarkRev,
        bool isFullSnapshot,
        ReadOnlySpan<BuildingWireEntry> entries)
    {
        if (landmarkRev == 0)
        {
            throw new ArgumentOutOfRangeException(nameof(landmarkRev), "Landmark revision must be >= 1.");
        }

        var sorted = new List<BuildingWireEntry>(entries.Length);
        for (int i = 0; i < entries.Length; i++)
        {
            sorted.Add(entries[i]);
        }

        SortAndDedupLastWins(sorted, static e => e.Id);

        int maxSectionBytes = MaxPacketBytes - LandmarkHeader;
        var slices = new List<(int Start, int Count)>(2);
        int pos = 0;
        while (true)
        {
            int start = pos;
            int take = 0;
            int bodyBytes = 0;
            ulong prev = 0;
            while (pos < sorted.Count)
            {
                ulong key = sorted[pos].Id;
                ulong delta = take == 0 ? key : key - prev;
                int entryBytes = VarIntSize(delta) + 1;
                if (VarIntSize((ulong)(take + 1)) + bodyBytes + entryBytes > maxSectionBytes)
                {
                    break;
                }

                bodyBytes += entryBytes;
                prev = key;
                take++;
                pos++;
            }

            slices.Add((start, take));
            if (pos >= sorted.Count)
            {
                break;
            }

            if (take == 0 || slices.Count >= MaxFullChunks)
            {
                throw new InvalidOperationException("Unable to pack landmark chunk within MTU.");
            }
        }

        byte chunkCount = (byte)slices.Count;
        var packets = new byte[chunkCount][];
        for (int c = 0; c < chunkCount; c++)
        {
            var s = slices[c];
            int bodyBytes = 0;
            ulong prev = 0;
            for (int i = 0; i < s.Count; i++)
            {
                ulong key = sorted[s.Start + i].Id;
                ulong delta = i == 0 ? key : key - prev;
                bodyBytes += VarIntSize(delta) + 1;
                prev = key;
            }

            int totalSize = LandmarkHeader + VarIntSize((ulong)s.Count) + bodyBytes;
            byte[] data = new byte[totalSize];
            Span<byte> span = data;
            span[0] = TypeStructLandmarks;
            span[1] = ProtocolVersion;
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(2), landmarkRev);
            span[6] = (byte)c;
            span[7] = chunkCount;
            span[8] = isFullSnapshot ? FlagFullLandmarkSnapshot : (byte)0;

            int offset = LandmarkHeader;
            WriteVarInt(span, ref offset, (ulong)s.Count);
            prev = 0;
            for (int i = 0; i < s.Count; i++)
            {
                BuildingWireEntry e = sorted[s.Start + i];
                ulong delta = i == 0 ? e.Id : e.Id - prev;
                WriteVarInt(span, ref offset, delta);
                span[offset++] = e.Flags.Raw;
                prev = e.Id;
            }

            packets[c] = data;
        }

        return packets;
    }

    public static bool TryDecodeLandmarkChunk(ReadOnlySpan<byte> data, out NetStructureLandmarksChunk chunk)
    {
        chunk = default;
        if (data.Length < LandmarkHeader || data.Length > MaxPacketBytes)
        {
            return false;
        }

        if (data[0] != TypeStructLandmarks || data[1] != ProtocolVersion)
        {
            return false;
        }

        uint landmarkRev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(2));
        byte chunkIndex = data[6];
        byte chunkCount = data[7];
        byte flags = data[8];

        if (landmarkRev == 0
            || chunkCount == 0
            || chunkCount > MaxFullChunks
            || chunkIndex >= chunkCount
            || (flags & ~FlagFullLandmarkSnapshot) != 0)
        {
            return false;
        }

        int offset = LandmarkHeader;
        if (!TryReadVarInt(data, ref offset, out ulong countU64) || countU64 > MaxEntriesPerPacket)
        {
            return false;
        }

        int count = (int)countU64;
        var entries = count == 0 ? Array.Empty<BuildingWireEntry>() : new BuildingWireEntry[count];
        ulong prev = 0;
        for (int i = 0; i < count; i++)
        {
            if (!TryReadVarInt(data, ref offset, out ulong delta) || offset >= data.Length)
            {
                return false;
            }

            if (i > 0 && delta == 0)
            {
                return false;
            }

            ulong key = i == 0 ? delta : prev + delta;
            if (i > 0 && key < prev)
            {
                return false;
            }

            byte rawFlags = data[offset++];
            entries[i] = new BuildingWireEntry(key, new BuildingDamageFlags(rawFlags));
            prev = key;
        }

        if (offset != data.Length)
        {
            return false;
        }

        chunk = new NetStructureLandmarksChunk
        {
            LandmarkRev = landmarkRev,
            ChunkIndex = chunkIndex,
            ChunkCount = chunkCount,
            IsFullSnapshot = (flags & FlagFullLandmarkSnapshot) != 0,
            Entries = entries,
        };
        return true;
    }

    // ------------------------------------------------------------------ Type 22: Ack

    /// <summary>
    /// Encodes a client → server <see cref="TypeStructAck"/> (type 22), bounded to
    /// <see cref="MaxAckCells"/> cells and <see cref="MaxAckBlocks"/> blocks (max 969 B).
    /// </summary>
    public static byte[] EncodeAck(
        bool hasLandmarkRev,
        uint landmarkRev,
        ReadOnlySpan<NetStructureCellAck> cells,
        ReadOnlySpan<NetStructureBlockAck> blocks)
    {
        int cellCount = System.Math.Min(cells.Length, MaxAckCells);
        int blockCount = System.Math.Min(blocks.Length, MaxAckBlocks);
        int size = 3 + (hasLandmarkRev ? 4 : 0) + 1 + cellCount * 12 + 1 + blockCount * 12;
        byte[] data = new byte[size];
        Span<byte> span = data;
        span[0] = TypeStructAck;
        span[1] = ProtocolVersion;
        span[2] = hasLandmarkRev ? FlagHasLandmarkRev : (byte)0;

        int offset = 3;
        if (hasLandmarkRev)
        {
            BinaryPrimitives.WriteUInt32LittleEndian(span.Slice(offset), landmarkRev);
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

    public static bool TryDecodeAck(ReadOnlySpan<byte> data, out NetStructureAck ack)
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
        if ((flags & ~FlagHasLandmarkRev) != 0)
        {
            return false;
        }

        bool hasLm = (flags & FlagHasLandmarkRev) != 0;
        int offset = 3;
        uint lmRev = 0;
        if (hasLm)
        {
            if (data.Length - offset < 4)
            {
                return false;
            }

            lmRev = BinaryPrimitives.ReadUInt32LittleEndian(data.Slice(offset));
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
            Cells = cells,
            Blocks = blocks,
        };
        return true;
    }

    // ------------------------------------------------------------------ Type 23: Detonation (cosmetic)

    public static byte[] EncodeDetonation(in NetStructureDetonation detonation)
    {
        byte[] data = new byte[DetonationPacketSize];
        Span<byte> span = data;
        span[0] = TypeStructDetonation;
        span[1] = ProtocolVersion;
        span[2] = detonation.IsEcef ? FlagDetonationEcef : (byte)0;
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(3), detonation.Position.X);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(11), detonation.Position.Y);
        BinaryPrimitives.WriteDoubleLittleEndian(span.Slice(19), detonation.Position.Z);
        BinaryPrimitives.WriteSingleLittleEndian(span.Slice(27), detonation.DamageRadiusM);
        BinaryPrimitives.WriteSingleLittleEndian(span.Slice(31), detonation.ExplosiveMassKg);
        return data;
    }

    public static bool TryDecodeDetonation(ReadOnlySpan<byte> data, out NetStructureDetonation detonation)
    {
        detonation = default;
        if (data.Length != DetonationPacketSize
            || data[0] != TypeStructDetonation
            || data[1] != ProtocolVersion)
        {
            return false;
        }

        byte flags = data[2];
        if ((flags & ~FlagDetonationEcef) != 0)
        {
            return false;
        }

        double x = BinaryPrimitives.ReadDoubleLittleEndian(data.Slice(3));
        double y = BinaryPrimitives.ReadDoubleLittleEndian(data.Slice(11));
        double z = BinaryPrimitives.ReadDoubleLittleEndian(data.Slice(19));
        float radius = BinaryPrimitives.ReadSingleLittleEndian(data.Slice(27));
        float mass = BinaryPrimitives.ReadSingleLittleEndian(data.Slice(31));

        if (!double.IsFinite(x) || !double.IsFinite(y) || !double.IsFinite(z)
            || !float.IsFinite(radius) || !float.IsFinite(mass)
            || radius < 0.0f || mass < 0.0f)
        {
            return false;
        }

        detonation = new NetStructureDetonation
        {
            Position = new Vec3(x, y, z),
            DamageRadiusM = radius,
            ExplosiveMassKg = mass,
            IsEcef = (flags & FlagDetonationEcef) != 0,
        };
        return true;
    }

    // ------------------------------------------------------------------ Type 24: Compat handshake

    public static byte[] EncodeCompat(in NetStructureCompat compat)
    {
        byte[] data = new byte[CompatPacketSize];
        Span<byte> span = data;
        span[0] = TypeStructCompat;
        span[1] = compat.ProtocolVersion;
        BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(2), compat.SourcePinFingerprint);
        BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(10), compat.RegionCount);
        BinaryPrimitives.WriteUInt16LittleEndian(span.Slice(12), compat.MaxTrackedPerCell);
        return data;
    }

    /// <summary>
    /// Decodes a <see cref="TypeStructCompat"/> handshake message. Returns <see langword="true"/>
    /// even when <see cref="NetStructureCompat.ProtocolVersion"/> differs from <see cref="ProtocolVersion"/>
    /// so callers can check <see cref="NetStructureCompat.IsVersionCompatible"/> and report the exact mismatch.
    /// </summary>
    public static bool TryDecodeCompat(ReadOnlySpan<byte> data, out NetStructureCompat compat)
    {
        compat = default;
        if (data.Length != CompatPacketSize || data[0] != TypeStructCompat)
        {
            return false;
        }

        compat = new NetStructureCompat
        {
            ProtocolVersion = data[1],
            SourcePinFingerprint = BinaryPrimitives.ReadUInt64LittleEndian(data.Slice(2)),
            RegionCount = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(10)),
            MaxTrackedPerCell = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(12)),
        };
        return true;
    }

    // ------------------------------------------------------------------ building-section codec helpers

    private static void SplitAndSortEntries(
        ReadOnlySpan<BuildingWireEntry> entries,
        out List<BuildingWireEntry> osm,
        out List<BuildingWireEntry> proc)
    {
        osm = new List<BuildingWireEntry>(entries.Length);
        proc = new List<BuildingWireEntry>();

        for (int i = 0; i < entries.Length; i++)
        {
            BuildingWireEntry e = entries[i];
            if (StructureIdentity.IsProcedural(e.Id))
            {
                proc.Add(e);
            }
            else
            {
                // Canonicalise defensively in case caller passes a non-canonical OSM part id.
                ulong canonical = StructureIdentity.CanonicalId(e.Id, 0);
                osm.Add(new BuildingWireEntry(canonical, e.Flags));
            }
        }

        SortAndDedupLastWins(osm, static e => StructureIdentity.CompactOsmId(e.Id));
        SortAndDedupLastWins(proc, static e => e.Id);
    }

    private static void SortAndDedupLastWins(List<BuildingWireEntry> list, Func<BuildingWireEntry, ulong> keySelector)
    {
        int n = list.Count;
        if (n <= 1)
        {
            return;
        }

        // Preserve original arrival index so duplicate IDs deterministically keep the latest state.
        var keyed = new (ulong Key, int Order, BuildingWireEntry Entry)[n];
        for (int i = 0; i < n; i++)
        {
            keyed[i] = (keySelector(list[i]), i, list[i]);
        }

        Array.Sort(keyed, static (a, b) =>
        {
            int cmp = a.Key.CompareTo(b.Key);
            return cmp != 0 ? cmp : a.Order.CompareTo(b.Order);
        });

        list.Clear();
        for (int i = 0; i < n; i++)
        {
            if (i + 1 < n && keyed[i].Key == keyed[i + 1].Key)
            {
                continue;
            }

            list.Add(keyed[i].Entry);
        }
    }

    private static int MeasureBuildingSection(
        List<BuildingWireEntry> osm,
        int osmStart,
        int osmCount,
        List<BuildingWireEntry> proc,
        int procStart,
        int procCount)
    {
        int bytes = VarIntSize((ulong)osmCount);
        ulong prevCompact = 0;
        for (int i = 0; i < osmCount; i++)
        {
            ulong compact = StructureIdentity.CompactOsmId(osm[osmStart + i].Id);
            ulong delta = i == 0 ? compact : compact - prevCompact;
            bytes += VarIntSize(delta) + 1;
            prevCompact = compact;
        }

        bytes += VarIntSize((ulong)procCount) + procCount * 9;
        return bytes;
    }

    private static void WriteBuildingSection(
        Span<byte> span,
        ref int offset,
        List<BuildingWireEntry> osm,
        int osmStart,
        int osmCount,
        List<BuildingWireEntry> proc,
        int procStart,
        int procCount)
    {
        WriteVarInt(span, ref offset, (ulong)osmCount);
        ulong prevCompact = 0;
        for (int i = 0; i < osmCount; i++)
        {
            BuildingWireEntry e = osm[osmStart + i];
            ulong compact = StructureIdentity.CompactOsmId(e.Id);
            ulong delta = i == 0 ? compact : compact - prevCompact;
            WriteVarInt(span, ref offset, delta);
            span[offset++] = e.Flags.Raw;
            prevCompact = compact;
        }

        WriteVarInt(span, ref offset, (ulong)procCount);
        for (int i = 0; i < procCount; i++)
        {
            BuildingWireEntry e = proc[procStart + i];
            BinaryPrimitives.WriteUInt64LittleEndian(span.Slice(offset), e.Id);
            offset += 8;
            span[offset++] = e.Flags.Raw;
        }
    }

    private static bool TryReadBuildingSection(
        ReadOnlySpan<byte> data,
        ref int offset,
        out BuildingWireEntry[] entries)
    {
        entries = Array.Empty<BuildingWireEntry>();
        if (!TryReadVarInt(data, ref offset, out ulong osmCountU64) || osmCountU64 > MaxEntriesPerPacket)
        {
            return false;
        }

        int osmCount = (int)osmCountU64;
        var list = osmCount > 0 ? new List<BuildingWireEntry>(osmCount) : null;
        ulong prevCompact = 0;
        for (int i = 0; i < osmCount; i++)
        {
            if (!TryReadVarInt(data, ref offset, out ulong delta) || offset >= data.Length)
            {
                return false;
            }

            if (i > 0 && delta == 0)
            {
                return false;
            }

            ulong compact = i == 0 ? delta : prevCompact + delta;
            if (i > 0 && compact < prevCompact)
            {
                return false;
            }

            // Reject top bits that would overflow into bit 63 (ProceduralBit) after ExpandOsmId.
            if ((compact >> 61) != 0)
            {
                return false;
            }

            ulong id = StructureIdentity.ExpandOsmId(compact);
            byte rawFlags = data[offset++];
            list!.Add(new BuildingWireEntry(id, new BuildingDamageFlags(rawFlags)));
            prevCompact = compact;
        }

        if (!TryReadVarInt(data, ref offset, out ulong procCountU64)
            || procCountU64 > MaxEntriesPerPacket
            || osmCount + (int)procCountU64 > MaxEntriesPerPacket)
        {
            return false;
        }

        int procCount = (int)procCountU64;
        if (procCount > 0)
        {
            if (data.Length - offset < procCount * 9)
            {
                return false;
            }

            list ??= new List<BuildingWireEntry>(procCount);
            ulong prevProc = 0;
            for (int i = 0; i < procCount; i++)
            {
                ulong id = BinaryPrimitives.ReadUInt64LittleEndian(data.Slice(offset));
                offset += 8;
                byte rawFlags = data[offset++];
                if (!StructureIdentity.IsProcedural(id))
                {
                    return false;
                }

                if (i > 0 && id <= prevProc)
                {
                    return false;
                }

                list.Add(new BuildingWireEntry(id, new BuildingDamageFlags(rawFlags)));
                prevProc = id;
            }
        }

        entries = list is null ? Array.Empty<BuildingWireEntry>() : list.ToArray();
        return true;
    }

    // ------------------------------------------------------------------ unsigned LEB128 varint

    internal static int VarIntSize(ulong value)
    {
        int size = 1;
        while (value >= 0x80UL)
        {
            value >>= 7;
            size++;
        }

        return size;
    }

    internal static void WriteVarInt(Span<byte> destination, ref int offset, ulong value)
    {
        while (value >= 0x80UL)
        {
            destination[offset++] = (byte)((value & 0x7FUL) | 0x80UL);
            value >>= 7;
        }

        destination[offset++] = (byte)value;
    }

    internal static bool TryReadVarInt(ReadOnlySpan<byte> source, ref int offset, out ulong value)
    {
        value = 0;
        int shift = 0;
        for (int i = 0; i < 10; i++)
        {
            if (offset >= source.Length)
            {
                value = 0;
                return false;
            }

            byte b = source[offset++];
            if (i == 9 && b > 1)
            {
                value = 0;
                return false;
            }

            value |= (ulong)(b & 0x7F) << shift;
            if ((b & 0x80) == 0)
            {
                return true;
            }

            shift += 7;
        }

        value = 0;
        return false;
    }
}

/// <summary>
/// Bounded, out-of-order reassembler for chunked <see cref="DestructionNetProtocol.TypeStructCellFull"/>
/// messages on a client. Deduplicates repeated chunks, supersedes stale revisions immediately,
/// and bounds concurrent in-flight cells to prevent memory growth under packet loss or fuzzing.
/// </summary>
public sealed class CellFullReassembler
{
    public const int DefaultMaxPendingCells = 64;

    private sealed class PendingCell
    {
        public long CellKey;
        public int CellX;
        public int CellY;
        public uint Revision;
        public byte ChunkCount;
        public ulong ReceivedMask;
        public RazedSectorMask RazedMask;
        public BuildingWireEntry[][] Chunks = Array.Empty<BuildingWireEntry[]>();
        public ulong TouchSeq;
    }

    private readonly int _maxPending;
    private readonly Dictionary<long, PendingCell> _pending = new();
    private ulong _touchSeq;

    public CellFullReassembler(int maxPendingCells = DefaultMaxPendingCells)
    {
        if (maxPendingCells < 1)
        {
            throw new ArgumentOutOfRangeException(nameof(maxPendingCells));
        }

        _maxPending = maxPendingCells;
    }

    public int PendingCount => _pending.Count;

    public void Clear() => _pending.Clear();

    public void CancelCell(int cellX, int cellY) =>
        _pending.Remove(StructureIdentity.PackCellKey(cellX, cellY));

    /// <summary>
    /// Feeds one decoded <see cref="NetStructureCellFullChunk"/>. Returns <see langword="true"/>
    /// with the complete merged cell snapshot when all chunks for <c>chunk.ToRev</c> have arrived.
    /// </summary>
    public bool TryAddChunk(
        in NetStructureCellFullChunk chunk,
        out uint completedRev,
        out RazedSectorMask completedRazedMask,
        out BuildingWireEntry[] completedEntries)
    {
        completedRev = 0;
        completedRazedMask = default;
        completedEntries = Array.Empty<BuildingWireEntry>();

        if (chunk.ToRev == 0
            || chunk.ChunkCount == 0
            || chunk.ChunkCount > DestructionNetProtocol.MaxFullChunks
            || chunk.ChunkIndex >= chunk.ChunkCount)
        {
            return false;
        }

        // Fast path for single-chunk snapshots (no dictionary entry needed).
        if (chunk.ChunkCount == 1)
        {
            long fastKey = StructureIdentity.PackCellKey(chunk.CellX, chunk.CellY);
            if (_pending.TryGetValue(fastKey, out PendingCell? existing) && existing.Revision > chunk.ToRev)
            {
                return false;
            }

            _pending.Remove(fastKey);
            completedRev = chunk.ToRev;
            completedRazedMask = chunk.HasRazedMask ? chunk.RazedMask : default;
            completedEntries = chunk.Entries ?? Array.Empty<BuildingWireEntry>();
            return true;
        }

        long cellKey = StructureIdentity.PackCellKey(chunk.CellX, chunk.CellY);
        if (!_pending.TryGetValue(cellKey, out PendingCell? state))
        {
            if (_pending.Count >= _maxPending)
            {
                EvictOldest();
            }

            state = new PendingCell
            {
                CellKey = cellKey,
                CellX = chunk.CellX,
                CellY = chunk.CellY,
                Revision = chunk.ToRev,
                ChunkCount = chunk.ChunkCount,
                Chunks = new BuildingWireEntry[chunk.ChunkCount][],
            };
            _pending.Add(cellKey, state);
        }
        else if (chunk.ToRev < state.Revision)
        {
            return false;
        }
        else if (chunk.ToRev > state.Revision || chunk.ChunkCount != state.ChunkCount)
        {
            state.Revision = chunk.ToRev;
            state.ChunkCount = chunk.ChunkCount;
            state.ReceivedMask = 0UL;
            state.RazedMask = default;
            state.Chunks = new BuildingWireEntry[chunk.ChunkCount][];
        }

        state.TouchSeq = ++_touchSeq;
        ulong bit = 1UL << chunk.ChunkIndex;
        if ((state.ReceivedMask & bit) == 0UL)
        {
            state.ReceivedMask |= bit;
            state.Chunks[chunk.ChunkIndex] = chunk.Entries ?? Array.Empty<BuildingWireEntry>();
            if (chunk.ChunkIndex == 0)
            {
                state.RazedMask = chunk.HasRazedMask ? chunk.RazedMask : default;
            }
        }

        ulong expectedMask = state.ChunkCount == 64 ? ulong.MaxValue : (1UL << state.ChunkCount) - 1UL;
        if (state.ReceivedMask != expectedMask)
        {
            return false;
        }

        int total = 0;
        for (int i = 0; i < state.ChunkCount; i++)
        {
            total += state.Chunks[i].Length;
        }

        var merged = total == 0 ? Array.Empty<BuildingWireEntry>() : new BuildingWireEntry[total];
        int dst = 0;
        for (int i = 0; i < state.ChunkCount; i++)
        {
            BuildingWireEntry[] part = state.Chunks[i];
            Array.Copy(part, 0, merged, dst, part.Length);
            dst += part.Length;
        }

        completedRev = state.Revision;
        completedRazedMask = state.RazedMask;
        completedEntries = merged;
        _pending.Remove(cellKey);
        return true;
    }

    private void EvictOldest()
    {
        long oldestKey = 0;
        ulong oldestSeq = ulong.MaxValue;
        bool found = false;
        foreach (KeyValuePair<long, PendingCell> kvp in _pending)
        {
            if (kvp.Value.TouchSeq < oldestSeq)
            {
                oldestSeq = kvp.Value.TouchSeq;
                oldestKey = kvp.Key;
                found = true;
            }
        }

        if (found)
        {
            _pending.Remove(oldestKey);
        }
    }
}

/// <summary>
/// Out-of-order reassembler for chunked <see cref="DestructionNetProtocol.TypeStructLandmarks"/> messages.
/// </summary>
public sealed class LandmarkFullReassembler
{
    private uint _revision;
    private byte _chunkCount;
    private bool _isFullSnapshot;
    private ulong _receivedMask;
    private BuildingWireEntry[][] _chunks = Array.Empty<BuildingWireEntry[]>();

    public void Clear()
    {
        _revision = 0;
        _chunkCount = 0;
        _receivedMask = 0UL;
        _chunks = Array.Empty<BuildingWireEntry[]>();
    }

    public bool TryAddChunk(
        in NetStructureLandmarksChunk chunk,
        out uint completedRev,
        out bool isFullSnapshot,
        out BuildingWireEntry[] completedEntries)
    {
        completedRev = 0;
        isFullSnapshot = false;
        completedEntries = Array.Empty<BuildingWireEntry>();

        if (chunk.LandmarkRev == 0
            || chunk.ChunkCount == 0
            || chunk.ChunkCount > DestructionNetProtocol.MaxFullChunks
            || chunk.ChunkIndex >= chunk.ChunkCount)
        {
            return false;
        }

        if (chunk.ChunkCount == 1)
        {
            if (chunk.LandmarkRev < _revision)
            {
                return false;
            }

            Clear();
            completedRev = chunk.LandmarkRev;
            isFullSnapshot = chunk.IsFullSnapshot;
            completedEntries = chunk.Entries ?? Array.Empty<BuildingWireEntry>();
            return true;
        }

        if (chunk.LandmarkRev < _revision)
        {
            return false;
        }

        if (chunk.LandmarkRev > _revision
            || chunk.ChunkCount != _chunkCount
            || chunk.IsFullSnapshot != _isFullSnapshot)
        {
            _revision = chunk.LandmarkRev;
            _chunkCount = chunk.ChunkCount;
            _isFullSnapshot = chunk.IsFullSnapshot;
            _receivedMask = 0UL;
            _chunks = new BuildingWireEntry[chunk.ChunkCount][];
        }

        ulong bit = 1UL << chunk.ChunkIndex;
        if ((_receivedMask & bit) == 0UL)
        {
            _receivedMask |= bit;
            _chunks[chunk.ChunkIndex] = chunk.Entries ?? Array.Empty<BuildingWireEntry>();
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

        var merged = total == 0 ? Array.Empty<BuildingWireEntry>() : new BuildingWireEntry[total];
        int dst = 0;
        for (int i = 0; i < _chunkCount; i++)
        {
            BuildingWireEntry[] part = _chunks[i];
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
