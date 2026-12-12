using System;
using System.Buffers;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Numerics;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public readonly struct PolygonEdge
{
    public readonly short Xi;
    public readonly short Yi;
    public readonly short Xj;
    public readonly short Yj;

    public PolygonEdge(short xi, short yi, short xj, short yj)
    {
        Xi = xi;
        Yi = yi;
        Xj = xj;
        Yj = yj;
    }
}

public sealed class PolygonEdgeIndex
{
    public const float BandHeightMeters = 64.0f;
    public const int MinPolygonVerticesForIndex = 128;
    public const int MaxBands = 512;

    public readonly float OriginY;
    public readonly double InvBandHeight;
    public readonly int BandCount;
    public readonly int[] BandStarts;
    public readonly PolygonEdge[] Edges;

    public PolygonEdgeIndex(
        float originY,
        double invBandHeight,
        int bandCount,
        int[] bandStarts,
        PolygonEdge[] edges)
    {
        OriginY = originY;
        InvBandHeight = invBandHeight;
        BandCount = bandCount;
        BandStarts = bandStarts;
        Edges = edges;
    }
}

/// <summary>
/// Compact value representation of one wood/swamp polygon inside a <see cref="ForestTile"/>.
/// Contiguous ring offsets and vertices live on the parent <see cref="ForestTile"/> to
/// eliminate per-polygon heap arrays and GC pressure.
/// </summary>
public struct ForestPolygon
{
    public float MinX;
    public float MinY;
    public float MaxX;
    public float MaxY;
    public int RingStart;
    public int RingCount;
    public int EdgeIndexOneBased;
    public ulong WeightsPacked;
    public byte Leaf;
    public bool IsSwamp;

    public readonly byte WeightAt(int species) =>
        (uint)species < (uint)ForestTile.SpeciesCount
            ? (byte)((WeightsPacked >> (species * 8)) & 0xFFul)
            : (byte)0;

    public static ulong PackWeights(ReadOnlySpan<byte> weights)
    {
        ulong packed = 0;
        int count = Math.Min(ForestTile.SpeciesCount, weights.Length);
        for (int i = 0; i < count; i++)
        {
            packed |= (ulong)weights[i] << (i * 8);
        }

        return packed;
    }
}

/// <summary>
/// Decoded 16 km <c>ISF1</c> forest tile with flat polygon, ring-start, and vertex arrays.
/// Pure C# (no Godot dependency) so unit tests verify decode, species selection, and canopy
/// rasterization directly.
/// </summary>
public sealed class ForestTile
{
    public const int SpeciesCount = 6;
    public const int TileMeters = 16000;
    public const int CanopyPixels = TileMeters / 16;
    public const int CanopySampleMeters = 8;
    public const int CanopySamples = TileMeters / CanopySampleMeters;

    public int X;
    public int Y;
    public long Bytes;
    public ForestPolygon[] Polygons = Array.Empty<ForestPolygon>();
    public int[] RingStarts = Array.Empty<int>();
    public Vector2[] Points = Array.Empty<Vector2>();
    public PolygonEdgeIndex[] EdgeIndices = Array.Empty<PolygonEdgeIndex>();
    internal volatile bool EdgeIndicesBuilt;
    internal readonly object EdgeIndexLock = new();
    public int MaskWidth;
    public int MaskHeight;
    public byte[] Coverage = Array.Empty<byte>();
    public byte[] LeafCells = Array.Empty<byte>();
    public byte[] SwampCells = Array.Empty<byte>();
    public long[,] LeafWeights = new long[3, SpeciesCount];
    public long[] LeafWeightTotals = new long[3];
    public double[] UplandCanopyHeights = new double[4];
    public double[] SwampCanopyHeights = new double[4];
    public bool CanopyPageFailed;

    public bool Covered(int cell) =>
        (Coverage[cell >> 3] & (1 << (7 - (cell & 7)))) != 0;

    public int LeafAt(int cell) =>
        (LeafCells[cell >> 2] >> (6 - 2 * (cell & 3))) & 3;

    public bool IsSwampCell(int cell) =>
        SwampCells.Length > (cell >> 3)
        && (SwampCells[cell >> 3] & (1 << (7 - (cell & 7)))) != 0;
}

/// <summary>
/// Reusable LOH scratch buffers (~10 MB) for <see cref="ForestTileCodec.RasterizeCanopy"/>.
/// Held by <c>ForestStreamer</c> (at most one canopy worker runs at a time) and released on exit.
/// </summary>
public sealed class ForestCanopyScratch
{
    public const int SampleBufferSize = ForestTile.CanopySamples * ForestTile.CanopySamples;
    public const int OutputBufferSize = ForestTile.CanopyPixels * ForestTile.CanopyPixels * 2;

    public byte[]? Samples;
    public byte[]? Weights;
    public List<double>?[]? Crossings;
    public byte[]? Output;

    public void EnsureAllocated()
    {
        Samples ??= new byte[SampleBufferSize];
        Weights ??= new byte[SampleBufferSize];
        Crossings ??= new List<double>?[ForestTile.CanopySamples];
        Output ??= new byte[OutputBufferSize];
    }

    public void ClearWorkBuffers()
    {
        if (Samples is not null)
        {
            Array.Clear(Samples);
        }

        if (Weights is not null)
        {
            Array.Clear(Weights);
        }

        if (Crossings is not null)
        {
            for (int i = 0; i < Crossings.Length; i++)
            {
                Crossings[i]?.Clear();
            }
        }
    }

    public void Release()
    {
        Samples = null;
        Weights = null;
        Crossings = null;
        Output = null;
    }
}

/// <summary>
/// Pooled <c>ISF1</c> tile decoder, flat polygon queries, and canopy rasterizer.
/// </summary>
public static class ForestTileCodec
{
    private static readonly ArrayPool<byte> DecodePool =
        ArrayPool<byte>.Create(maxArrayLength: 16 * 1024 * 1024, maxArraysPerBucket: 4);

    public static ForestTile? DecodeFromFile(int tileX, int tileY, string filePath)
    {
        try
        {
            using var fs = new FileStream(
                filePath,
                FileMode.Open,
                FileAccess.Read,
                FileShare.Read,
                bufferSize: 16384);
            return DecodeFromGzipStream(tileX, tileY, fs.Length, fs);
        }
        catch
        {
            return null;
        }
    }

    public static ForestTile? DecodeFromCompressedBytes(int tileX, int tileY, byte[] compressed)
    {
        if (compressed is null || compressed.Length == 0)
        {
            return null;
        }

        try
        {
            using var input = new MemoryStream(compressed, writable: false);
            return DecodeFromGzipStream(tileX, tileY, compressed.Length, input);
        }
        catch
        {
            return null;
        }
    }

    public static ForestTile? DecodeFromGzipStream(int tileX, int tileY, long compressedBytes, Stream gzipInput)
    {
        byte[]? decompressed = null;
        try
        {
            using var gzip = new GZipStream(gzipInput, CompressionMode.Decompress, leaveOpen: true);
            long estimatedLong = Math.Max(65536L, compressedBytes * 3L);
            int initialCapacity = (int)Math.Min(estimatedLong, 16 * 1024 * 1024);
            decompressed = DecodePool.Rent(initialCapacity);
            int totalRead = 0;
            while (true)
            {
                if (totalRead == decompressed.Length)
                {
                    byte[] next = DecodePool.Rent(decompressed.Length * 2);
                    Buffer.BlockCopy(decompressed, 0, next, 0, totalRead);
                    DecodePool.Return(decompressed);
                    decompressed = next;
                }

                int read = gzip.Read(decompressed, totalRead, decompressed.Length - totalRead);
                if (read == 0)
                {
                    break;
                }

                totalRead += read;
            }

            return DecodeUncompressed(tileX, tileY, compressedBytes, decompressed.AsSpan(0, totalRead));
        }
        catch
        {
            return null;
        }
        finally
        {
            if (decompressed is not null)
            {
                DecodePool.Return(decompressed);
            }
        }
    }

    public static ForestTile? DecodeUncompressed(int tileX, int tileY, long compressedBytes, ReadOnlySpan<byte> data)
    {
        if (data.Length < 8 || data[0] != (byte)'I' || data[1] != (byte)'S'
            || data[2] != (byte)'F' || data[3] != (byte)'1')
        {
            return null;
        }

        int count = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(4, 4));
        if (count < 0)
        {
            return null;
        }

        // Pass 1: count total rings and vertices so RingStarts and Points allocate exact-sized arrays.
        int scanOffset = 8;
        int totalRings = 0;
        int totalPoints = 0;
        for (int p = 0; p < count; p++)
        {
            if (scanOffset + 4 + 1 + ForestTile.SpeciesCount + 2 > data.Length)
            {
                return null;
            }

            scanOffset += 4 + 1 + ForestTile.SpeciesCount;
            int rings = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(scanOffset, 2));
            scanOffset += 2;
            totalRings += rings;
            for (int r = 0; r < rings; r++)
            {
                if (scanOffset + 3 > data.Length)
                {
                    return null;
                }

                scanOffset++; // hole flag; even-odd handles holes
                int pts = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(scanOffset, 2));
                scanOffset += 2;
                int byteCount = pts * 4;
                if (scanOffset + byteCount > data.Length)
                {
                    return null;
                }

                totalPoints += pts;
                scanOffset += byteCount;
            }
        }

        var polygons = count == 0 ? Array.Empty<ForestPolygon>() : new ForestPolygon[count];
        var ringStarts = new int[totalRings + 1];
        var pointsArr = totalPoints == 0 ? Array.Empty<Vector2>() : new Vector2[totalPoints];

        // Pass 2: populate flat polygon/ring/point arrays.
        int offset = 8;
        int ringCursor = 0;
        int pointCursor = 0;
        for (int polygonIndex = 0; polygonIndex < count; polygonIndex++)
        {
            offset += 4; // osmId (unused at runtime)
            byte leaf = data[offset++];
            ulong weightsPacked = ForestPolygon.PackWeights(data.Slice(offset, ForestTile.SpeciesCount));
            offset += ForestTile.SpeciesCount;
            int rings = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(offset, 2));
            offset += 2;

            int polyRingStart = ringCursor;
            float minX = float.MaxValue, minY = float.MaxValue;
            float maxX = float.MinValue, maxY = float.MinValue;
            for (int ringIndex = 0; ringIndex < rings; ringIndex++)
            {
                offset++; // hole flag; even-odd handles holes
                int pts = BinaryPrimitives.ReadUInt16LittleEndian(data.Slice(offset, 2));
                offset += 2;
                ringStarts[ringCursor++] = pointCursor;
                for (int pt = 0; pt < pts; pt++)
                {
                    short x = BinaryPrimitives.ReadInt16LittleEndian(data.Slice(offset, 2));
                    short y = BinaryPrimitives.ReadInt16LittleEndian(data.Slice(offset + 2, 2));
                    offset += 4;
                    pointsArr[pointCursor++] = new Vector2(x, y);
                    if (x < minX) minX = x;
                    if (x > maxX) maxX = x;
                    if (y < minY) minY = y;
                    if (y > maxY) maxY = y;
                }
            }

            polygons[polygonIndex] = new ForestPolygon
            {
                MinX = minX,
                MinY = minY,
                MaxX = maxX,
                MaxY = maxY,
                RingStart = polyRingStart,
                RingCount = rings,
                WeightsPacked = weightsPacked,
                Leaf = leaf,
                IsSwamp = false,
            };
        }

        ringStarts[ringCursor] = pointCursor;

        if (offset + 12 > data.Length)
        {
            return null;
        }

        int maskWidth = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset, 4));
        int maskHeight = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset + 4, 4));
        offset += 8;
        int coverageLength = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset, 4));
        offset += 4;
        if (coverageLength < 0 || offset + coverageLength + 4 > data.Length)
        {
            return null;
        }

        byte[] coverage = data.Slice(offset, coverageLength).ToArray();
        offset += coverageLength;

        int leafLength = BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset, 4));
        offset += 4;
        if (leafLength < 0 || offset + leafLength > data.Length)
        {
            return null;
        }

        byte[] leafCells = data.Slice(offset, leafLength).ToArray();
        offset += leafLength;

        var tile = new ForestTile
        {
            X = tileX,
            Y = tileY,
            Bytes = compressedBytes,
            Polygons = polygons,
            RingStarts = ringStarts,
            Points = pointsArr,
            MaskWidth = maskWidth,
            MaskHeight = maskHeight,
            Coverage = coverage,
            LeafCells = leafCells,
        };

        if (ForestSwampRules.TryReadSwampExtension(
                data,
                offset,
                coverageLength,
                out ReadOnlySpan<byte> polyFlagsBitset,
                out ReadOnlySpan<byte> swampCellsSpan))
        {
            for (int i = 0; i < polygons.Length; i++)
            {
                polygons[i].IsSwamp = ForestSwampRules.IsPolygonSwamp(polyFlagsBitset, i);
            }

            tile.SwampCells = swampCellsSpan.ToArray();
        }

        // Edge indices are built lazily in EnsureEdgeIndices(tile) only if near-tree placement
        // ever reaches this 16 km tile, saving ~5-15 MB/tile for outer canopy-only tiles.

        // Aggregate area-weighted per-leaf species weights across upland polygons
        // so mid-tier billboards match the region's exact species distribution.
        for (int i = 0; i < polygons.Length; i++)
        {
            ref readonly ForestPolygon poly = ref polygons[i];
            if (poly.IsSwamp || poly.Leaf > 2)
            {
                continue;
            }

            long areaWeight = Math.Max(1L,
                (long)((poly.MaxX - poly.MinX) * (poly.MaxY - poly.MinY) / 1000.0f));
            long sum = 0;
            for (int s = 0; s < ForestTile.SpeciesCount; s++)
            {
                long weighted = poly.WeightAt(s) * areaWeight;
                tile.LeafWeights[poly.Leaf, s] += weighted;
                sum += weighted;
            }

            tile.LeafWeightTotals[poly.Leaf] += sum;
        }

        for (int leaf = 0; leaf < 4; leaf++)
        {
            tile.UplandCanopyHeights[leaf] = ForestCanopyHeights.ForLeafClass(
                leaf, tile.LeafWeights, ForestTile.SpeciesCount, isSwamp: false);
            tile.SwampCanopyHeights[leaf] = ForestCanopyHeights.ForLeafClass(
                leaf, tile.LeafWeights, ForestTile.SpeciesCount, isSwamp: true);
        }

        return tile;
    }

    public static void EnsureEdgeIndices(ForestTile tile)
    {
        if (tile.EdgeIndicesBuilt)
        {
            return;
        }

        lock (tile.EdgeIndexLock)
        {
            if (tile.EdgeIndicesBuilt)
            {
                return;
            }

            BuildPolygonEdgeIndices(tile);
            tile.EdgeIndicesBuilt = true;
        }
    }

    private static void BuildPolygonEdgeIndices(ForestTile tile)
    {
        ForestPolygon[] polygons = tile.Polygons;
        int[] ringStarts = tile.RingStarts;
        Vector2[] points = tile.Points;
        List<PolygonEdgeIndex>? indices = null;
        Span<int> countsBuf = stackalloc int[PolygonEdgeIndex.MaxBands];
        Span<int> cursorsBuf = stackalloc int[PolygonEdgeIndex.MaxBands];

        for (int p = 0; p < polygons.Length; p++)
        {
            ref ForestPolygon poly = ref polygons[p];
            int polyStartPt = ringStarts[poly.RingStart];
            int polyEndPt = ringStarts[poly.RingStart + poly.RingCount];
            int vertexCount = polyEndPt - polyStartPt;
            if (vertexCount < PolygonEdgeIndex.MinPolygonVerticesForIndex)
            {
                continue;
            }

            float originY = poly.MinY;
            float spanY = Math.Max(1.0f, poly.MaxY - originY);
            int bandCount = Math.Clamp(
                (int)MathF.Ceiling(spanY / PolygonEdgeIndex.BandHeightMeters),
                1,
                PolygonEdgeIndex.MaxBands);
            double bandHeight = Math.Max(
                PolygonEdgeIndex.BandHeightMeters,
                (spanY + 1e-3) / PolygonEdgeIndex.MaxBands);
            double invBandHeight = 1.0 / bandHeight;
            bandCount = Math.Clamp(
                (int)Math.Floor(spanY * invBandHeight) + 1,
                1,
                PolygonEdgeIndex.MaxBands);

            Span<int> counts = countsBuf.Slice(0, bandCount);
            counts.Clear();

            int totalEntries = 0;
            int ringEnd = poly.RingStart + poly.RingCount;
            for (int r = poly.RingStart; r < ringEnd; r++)
            {
                int start = ringStarts[r];
                int end = ringStarts[r + 1];
                for (int i = start, j = end - 1; i < end; j = i++)
                {
                    float yi = points[i].Y;
                    float yj = points[j].Y;
                    if (yi == yj)
                    {
                        continue;
                    }

                    double yMin = yi < yj ? yi : yj;
                    double yMax = yi > yj ? yi : yj;
                    int firstBand = Math.Clamp((int)Math.Floor((yMin - originY) * invBandHeight), 0, bandCount - 1);
                    int lastBand = Math.Clamp((int)Math.Floor((yMax - originY) * invBandHeight), 0, bandCount - 1);
                    for (int b = firstBand; b <= lastBand; b++)
                    {
                        counts[b]++;
                        totalEntries++;
                    }
                }
            }

            var bandStarts = new int[bandCount + 1];
            Span<int> cursors = cursorsBuf.Slice(0, bandCount);
            int running = 0;
            for (int b = 0; b < bandCount; b++)
            {
                bandStarts[b] = running;
                cursors[b] = running;
                running += counts[b];
            }
            bandStarts[bandCount] = running;

            var edges = totalEntries == 0 ? Array.Empty<PolygonEdge>() : new PolygonEdge[totalEntries];
            for (int r = poly.RingStart; r < ringEnd; r++)
            {
                int start = ringStarts[r];
                int end = ringStarts[r + 1];
                for (int i = start, j = end - 1; i < end; j = i++)
                {
                    float xi = points[i].X, yi = points[i].Y;
                    float xj = points[j].X, yj = points[j].Y;
                    if (yi == yj)
                    {
                        continue;
                    }

                    double yMin = yi < yj ? yi : yj;
                    double yMax = yi > yj ? yi : yj;
                    int firstBand = Math.Clamp((int)Math.Floor((yMin - originY) * invBandHeight), 0, bandCount - 1);
                    int lastBand = Math.Clamp((int)Math.Floor((yMax - originY) * invBandHeight), 0, bandCount - 1);
                    var edge = new PolygonEdge(
                        (short)Math.Clamp(MathF.Round(xi), short.MinValue, short.MaxValue),
                        (short)Math.Clamp(MathF.Round(yi), short.MinValue, short.MaxValue),
                        (short)Math.Clamp(MathF.Round(xj), short.MinValue, short.MaxValue),
                        (short)Math.Clamp(MathF.Round(yj), short.MinValue, short.MaxValue));
                    for (int b = firstBand; b <= lastBand; b++)
                    {
                        edges[cursors[b]++] = edge;
                    }
                }
            }

            indices ??= new List<PolygonEdgeIndex>();
            indices.Add(new PolygonEdgeIndex(originY, invBandHeight, bandCount, bandStarts, edges));
            poly.EdgeIndexOneBased = indices.Count;
        }

        if (indices is not null)
        {
            tile.EdgeIndices = indices.ToArray();
        }
    }

    public static bool PointInPolygon(ForestTile tile, in ForestPolygon polygon, double x, double y)
    {
        if (x < polygon.MinX || x > polygon.MaxX || y < polygon.MinY || y > polygon.MaxY)
        {
            return false;
        }

        if (polygon.EdgeIndexOneBased > 0)
        {
            PolygonEdgeIndex idx = tile.EdgeIndices[polygon.EdgeIndexOneBased - 1];
            int band = (int)Math.Floor((y - idx.OriginY) * idx.InvBandHeight);
            if ((uint)band >= (uint)idx.BandCount)
            {
                return false;
            }

            bool idxInside = false;
            int start = idx.BandStarts[band];
            int end = idx.BandStarts[band + 1];
            PolygonEdge[] edges = idx.Edges;
            for (int e = start; e < end; e++)
            {
                ref readonly PolygonEdge edge = ref edges[e];
                if ((edge.Yi > y) != (edge.Yj > y)
                    && x < (edge.Xj - edge.Xi) * (y - edge.Yi) / (edge.Yj - edge.Yi) + edge.Xi)
                {
                    idxInside = !idxInside;
                }
            }

            return idxInside;
        }

        return PointInPolygonBruteForce(tile, in polygon, x, y);
    }

    public static bool PointInPolygonBruteForce(ForestTile tile, in ForestPolygon polygon, double x, double y)
    {
        bool inside = false;
        int ringStart = polygon.RingStart;
        int ringEnd = ringStart + polygon.RingCount;
        int[] ringStarts = tile.RingStarts;
        Vector2[] points = tile.Points;
        for (int r = ringStart; r < ringEnd; r++)
        {
            int start = ringStarts[r];
            int end = ringStarts[r + 1];
            for (int i = start, j = end - 1; i < end; j = i++)
            {
                float xi = points[i].X, yi = points[i].Y;
                float xj = points[j].X, yj = points[j].Y;
                if ((yi > y) != (yj > y)
                    && x < (xj - xi) * (y - yi) / (yj - yi) + xi)
                {
                    inside = !inside;
                }
            }
        }

        return inside;
    }

    public static int PickSpecies(in ForestPolygon polygon, uint hash)
    {
        int total = 0;
        for (int i = 0; i < ForestTile.SpeciesCount; i++)
        {
            total += polygon.WeightAt(i);
        }

        if (total == 0)
        {
            return 0;
        }

        int target = (int)(hash % (uint)total);
        for (int i = 0; i < ForestTile.SpeciesCount; i++)
        {
            target -= polygon.WeightAt(i);
            if (target < 0)
            {
                return i;
            }
        }

        return 0;
    }

    public static byte[] RasterizeCanopy(ForestTile tile, ForestCanopyScratch? scratch = null)
    {
        // Four centre samples per texel preserve thin polygon gaps without the
        // inclusive edge fill of ISF1's binary placement grid. Upland forest
        // writes sample weight 2 (full coverage); wooded swamps write weight 1
        // (half coverage) and are rasterized first so upland takes precedence.
        scratch ??= new ForestCanopyScratch();
        scratch.EnsureAllocated();
        scratch.ClearWorkBuffers();

        byte[] samples = scratch.Samples!;
        byte[] weights = scratch.Weights!;
        List<double>?[] crossings = scratch.Crossings!;
        int[] ringStarts = tile.RingStarts;
        Vector2[] points = tile.Points;
        ForestPolygon[] polygons = tile.Polygons;

        for (int pass = 0; pass < 2; pass++)
        {
            bool swampPass = pass == 0;
            for (int p = 0; p < polygons.Length; p++)
            {
                ref readonly ForestPolygon polygon = ref polygons[p];
                if (polygon.IsSwamp != swampPass)
                {
                    continue;
                }

                int first = Math.Clamp(CanopySampleIndex(polygon.MinY), 0, ForestTile.CanopySamples);
                int end = Math.Clamp(CanopySampleIndex(polygon.MaxY), 0, ForestTile.CanopySamples);
                int ringEnd = polygon.RingStart + polygon.RingCount;
                for (int r = polygon.RingStart; r < ringEnd; r++)
                {
                    int start = ringStarts[r];
                    int stop = ringStarts[r + 1];
                    for (int i = start, j = stop - 1; i < stop; j = i++)
                    {
                        Vector2 a = points[j], b = points[i];
                        if (a.Y > b.Y)
                        {
                            (a, b) = (b, a);
                        }

                        int lo = Math.Max(first, CanopySampleIndex(a.Y));
                        int hi = Math.Min(end, CanopySampleIndex(b.Y));
                        if (lo >= hi)
                        {
                            continue;
                        }

                        double slope = (double)(b.X - a.X) / (b.Y - a.Y);
                        for (int row = lo; row < hi; row++)
                        {
                            double y = (row + 0.5) * ForestTile.CanopySampleMeters;
                            (crossings[row] ??= new List<double>())
                                .Add(a.X + (y - a.Y) * slope);
                        }
                    }
                }

                // Species order: beech, oak, spruce, pine, fir, birch. 0 is uncovered.
                int needles = polygon.WeightAt(2) + polygon.WeightAt(3) + polygon.WeightAt(4);
                int total = needles + polygon.WeightAt(0) + polygon.WeightAt(1) + polygon.WeightAt(5);
                byte sample = (byte)(1 + (total > 0 ? (needles * 254 + total / 2) / total : 127));
                byte sampleWeight = swampPass ? (byte)1 : (byte)2;
                for (int row = first; row < end; row++)
                {
                    if (crossings[row] is not { Count: > 0 } xs)
                    {
                        continue;
                    }

                    xs.Sort();
                    for (int i = 1; i < xs.Count; i += 2)
                    {
                        int left = Math.Clamp(CanopySampleIndex(xs[i - 1]), 0, ForestTile.CanopySamples);
                        int right = Math.Clamp(CanopySampleIndex(xs[i]), 0, ForestTile.CanopySamples);
                        samples.AsSpan(row * ForestTile.CanopySamples + left, right - left).Fill(sample);
                        weights.AsSpan(row * ForestTile.CanopySamples + left, right - left).Fill(sampleWeight);
                    }

                    xs.Clear();
                }
            }
        }

        byte[] data = scratch.Output!;
        for (int y = 0; y < ForestTile.CanopyPixels; y++)
        {
            for (int x = 0; x < ForestTile.CanopyPixels; x++)
            {
                int src = y * 2 * ForestTile.CanopySamples + x * 2;
                int wa = weights[src], wb = weights[src + 1];
                int wc = weights[src + ForestTile.CanopySamples], wd = weights[src + ForestTile.CanopySamples + 1];
                int wSum = wa + wb + wc + wd;
                int dst = (y * ForestTile.CanopyPixels + x) * 2;
                data[dst] = (byte)((wSum * 255 + 4) / 8);
                int nSum = (wa > 0 ? (samples[src] - 1) * wa : 0)
                    + (wb > 0 ? (samples[src + 1] - 1) * wb : 0)
                    + (wc > 0 ? (samples[src + ForestTile.CanopySamples] - 1) * wc : 0)
                    + (wd > 0 ? (samples[src + ForestTile.CanopySamples + 1] - 1) * wd : 0);
                data[dst + 1] = (byte)((nSum + 4) / 8);
            }
        }

        return data;
    }

    public static int CanopySampleIndex(double position) =>
        (int)Math.Ceiling(position / ForestTile.CanopySampleMeters - 0.5);
}
