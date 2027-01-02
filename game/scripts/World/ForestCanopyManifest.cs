using System;
using System.Collections.Generic;
using System.Text.Json;

namespace IronSkies.Game.World;

/// <summary>
/// Pure-C# canopy rect and manifest helper (spec 0017 step 3, spec 0021).
/// Keeps extended zone-30 forest addressing and optional east-page canopy
/// mapping engine-free so unit tests verify "absent = off" and beyond-square
/// coordinates without Godot.
/// </summary>
public readonly record struct ForestCanopyRect(double West, double South, double Width, double Height)
{
    public double East => West + Width;
    public double North => South + Height;

    public bool IsValid => Width > 0.0 && Height > 0.0
        && double.IsFinite(West) && double.IsFinite(South)
        && double.IsFinite(Width) && double.IsFinite(Height);

    /// <summary>
    /// Converts UTM30 local-metre bounds [west, south, width, height] into the
    /// Godot terrain-shader rect (x = east - originEast, z = -north + originNorth,
    /// width, height).
    /// </summary>
    public (float X, float Y, float Z, float W) ToShaderRect(double originEast, double originNorth) =>
        ((float)(West - originEast), (float)(-North + originNorth), (float)Width, (float)Height);

    /// <summary>
    /// Maps a local-metre (east, north) point into [0, 1]^2 north-up texture UV.
    /// Returns false when outside the rect.
    /// </summary>
    public bool TrySampleUv(double east, double north, out double u, out double v)
    {
        if (!IsValid)
        {
            u = 0.0;
            v = 0.0;
            return false;
        }

        u = (east - West) / Width;
        v = (North - north) / Height;
        return u >= 0.0 && u <= 1.0 && v >= 0.0 && v <= 1.0;
    }
}

public sealed record ForestCanopyManifest(
    string CanopyFile,
    ForestCanopyRect? CanopyRect,
    string? CanopyEastFile,
    ForestCanopyRect? CanopyEastRect)
{
    public static readonly ForestCanopyManifest Empty = new("canopy.png.bin", null, null, null);

    public bool HasEast =>
        !string.IsNullOrWhiteSpace(CanopyEastFile)
        && CanopyEastRect is { IsValid: true };

    /// <summary>
    /// The east canopy page only covers terrain beyond the flat ±2,000 km square
    /// and is therefore loaded only under --globe when declared in manifest.json.
    /// </summary>
    public bool ShouldLoadEast(bool isGlobe) => isGlobe && HasEast;

    public static ForestCanopyManifest Parse(string? json)
    {
        if (string.IsNullOrWhiteSpace(json))
        {
            return Empty;
        }

        try
        {
            using JsonDocument doc = JsonDocument.Parse(json);
            JsonElement root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object)
            {
                return Empty;
            }

            string canopyFile = TryGetString(root, "canopyFile") ?? "canopy.png.bin";
            ForestCanopyRect? canopyRect = TryGetRect(root, "canopyRect");
            string? eastFile = TryGetString(root, "canopyEastFile");
            ForestCanopyRect? eastRect = TryGetRect(root, "canopyEastRect");
            if (string.IsNullOrWhiteSpace(eastFile) || eastRect is not { IsValid: true })
            {
                eastFile = null;
                eastRect = null;
            }

            return new ForestCanopyManifest(canopyFile, canopyRect, eastFile, eastRect);
        }
        catch (JsonException)
        {
            return Empty;
        }
    }

    /// <summary>
    /// Mirrors the shader's coarse canopy page lookup: page 0 is the main ±half
    /// square, page 1 is the optional east page, and -1 means outside all pages
    /// (zero coverage, no border smear).
    /// </summary>
    public int SelectPage(
        double east, double north, double mainHalfExtent, bool isGlobe,
        out double u, out double v)
    {
        ForestCanopyRect mainRect = CanopyRect is { IsValid: true } explicitMain
            ? explicitMain
            : new ForestCanopyRect(-mainHalfExtent, -mainHalfExtent, 2.0 * mainHalfExtent, 2.0 * mainHalfExtent);

        if (mainRect.TrySampleUv(east, north, out u, out v))
        {
            return 0;
        }

        if (ShouldLoadEast(isGlobe) && CanopyEastRect is { } eastRect
            && eastRect.TrySampleUv(east, north, out u, out v))
        {
            return 1;
        }

        u = 0.0;
        v = 0.0;
        return -1;
    }

    private static string? TryGetString(JsonElement root, string name) =>
        root.TryGetProperty(name, out JsonElement value) && value.ValueKind == JsonValueKind.String
            ? value.GetString()
            : null;

    private static ForestCanopyRect? TryGetRect(JsonElement root, string name)
    {
        if (!root.TryGetProperty(name, out JsonElement arr)
            || arr.ValueKind != JsonValueKind.Array
            || arr.GetArrayLength() != 4)
        {
            return null;
        }

        double[] values = new double[4];
        for (int i = 0; i < 4; i++)
        {
            if (arr[i].ValueKind != JsonValueKind.Number || !arr[i].TryGetDouble(out values[i]))
            {
                return null;
            }
        }

        var rect = new ForestCanopyRect(values[0], values[1], values[2], values[3]);
        return rect.IsValid ? rect : null;
    }
}

/// <summary>
/// Tile addressing helpers matching <c>ForestStreamer</c> (16 km tiles, 3x3 ring).
/// </summary>
public static class ForestTileAddressing
{
    public const int TileMeters = 16_000;
    public const int CanopySide = 3;

    public static int TileIndex(double meters) => (int)Math.Floor(meters / TileMeters);

    public static int TileKey(int x, int y) => y * 100_000 + x;

    public static int CanopySlot(int x, int y) =>
        PosMod(x, CanopySide) + CanopySide * PosMod(y, CanopySide);

    private static int PosMod(int value, int modulus)
    {
        int remainder = value % modulus;
        return remainder < 0 ? remainder + modulus : remainder;
    }
}

/// <summary>
/// Deterministic near-ring stem spacing and distance thinning (spec 0017). Uses
/// 17.0 m near spacing (3,460 stems/km² &le; 650 m) paired with fuller interlocking
/// crowns and low-AGL forest-floor darkening so top-down views at &le; 600 m AGL read
/// as closed canopy well inside the GPU budget, while monotonically thinning in 32-bucket
/// steps down to 43.75 % (~1,514 stems/km²) past 1.55 km to match
/// <see cref="ForestMidThinning"/> (~1,465/km²) across the 1.8–2.0 km handover.
/// </summary>
public static class ForestNearThinning
{
    public const double SpacingMeters = 17.0;
    public const double JitterSpanMeters = 12.75; // +/- 6.375 m (0.75 * spacing)

    /// <summary>Number of buckets out of 32 kept at <paramref name="distance"/> metres.</summary>
    public static uint KeepBuckets(double distance)
    {
        if (distance <= 650.0)
        {
            return 32u; // 100 % (~3,460/km²)
        }

        if (distance <= 1100.0)
        {
            return 24u; // 75.0 % (~2,595/km²)
        }

        if (distance <= 1550.0)
        {
            return 18u; // 56.25 % (~1,946/km²)
        }

        return 14u; // 43.75 % (~1,514/km², matches Mid ~1,465/km²)
    }

    public static bool ShouldSkip(double distance, uint hash) =>
        (hash & 31u) >= KeepBuckets(distance);

    public static double StemsPerSquareKm(double distance) =>
        (1_000_000.0 / (SpacingMeters * SpacingMeters)) * (KeepBuckets(distance) / 32.0);
}

/// <summary>
/// Deterministic per-cell mid-billboard thinning (spec 0017). Uses an avalanched
/// per-cell hash (mod 8 buckets {0}, {0,1}, {0,1,2} for monotonic nesting and
/// zero diagonal period) matched to the near tier's ~1,500 trees/km² density at
/// the 2 km handover: 37.5 % &le; 2.7 km (~1,465/km²), 25 % for 2.7–3.8 km
/// (~977/km²), and 12.5 % beyond 3.8 km or above 1.5 km AGL (~488/km²).
/// </summary>
public static class ForestMidThinning
{
    public const int Salt = 17;

    /// <summary>Number of buckets out of 8 kept for this distance and AGL.</summary>
    public static uint KeepBuckets(double distance, double agl)
    {
        if (agl > 1500.0 || distance > 3800.0)
        {
            return 1u; // 12.5 %
        }

        return distance <= 2700.0 ? 3u : 2u; // 37.5 % near handover, 25 % mid-far
    }

    public static bool ShouldSkip(int tileX, int tileY, int cx, int cy, double distance, double agl)
    {
        uint keep = KeepBuckets(distance, agl);
        return (CellHash(tileX, tileY, cx, cy, Salt) & 7u) >= keep;
    }

    public static uint CellHash(int tileX, int tileY, int cx, int cy, int salt)
    {
        uint hash = 2166136261u;
        hash = Mix(hash, (uint)tileX);
        hash = Mix(hash, (uint)tileY);
        hash = Mix(hash, (uint)cx);
        hash = Mix(hash, (uint)cy);
        hash = Mix(hash, (uint)salt);
        hash ^= hash >> 16;
        hash *= 0x85EBCA6Bu;
        hash ^= hash >> 13;
        return hash;
    }

    private static uint Mix(uint hash, uint value)
    {
        hash ^= value;
        hash *= 16777619u;
        hash ^= hash >> 13;
        return hash;
    }
}

/// <summary>
/// Pure-C# wooded-swamp (<c>wetland=swamp</c>) parameters and optional <c>SWP1</c>
/// tile-extension decoder (spec 0017). Old tiles without <c>SWP1</c> decode with
/// <c>HasSwamp = false</c> (absent = off).
/// </summary>
public static class ForestSwampRules
{
    /// <summary>Tree stem density multiplier relative to upland high forest (~50 %).</summary>
    public const float DensityFactor = 0.5f;

    /// <summary>Height/scale multiplier relative to upland high forest (~11-18 m alder/birch/willow).</summary>
    public const float ScaleFactor = 0.65f;

    /// <summary>Hash salt used to thin swamp stands deterministically to 50 % density.</summary>
    public const int DensitySalt = 19;

    public static bool ShouldSkipForSwampDensity(uint hash) => (hash & 1u) != 0u;

    public static int MidSwampSpecies(int leaf, uint hash)
    {
        int roll = (int)(hash % 100u);
        return leaf switch
        {
            1 => roll < 65 ? 3 : 2,                                    // pine 65 %, spruce 35 %
            2 => roll < 50 ? 5 : roll < 65 ? 1 : roll < 90 ? 3 : 2,    // birch, oak, pine, spruce
            _ => roll < 70 ? 5 : 1,                                    // birch 70 %, oak 30 % (no beech)
        };
    }

    /// <summary>
    /// Zero-copy <c>ReadOnlySpan&lt;byte&gt;</c> decoder for an optional trailing <c>SWP1</c>
    /// block starting at <paramref name="offset"/> in an uncompressed <c>ISF1</c> forest
    /// tile buffer. Returns slices into <paramref name="data"/> without allocating.
    /// </summary>
    public static bool TryReadSwampExtension(
        ReadOnlySpan<byte> data,
        int offset,
        int expectedCellBytes,
        out ReadOnlySpan<byte> polygonFlagsBitset,
        out ReadOnlySpan<byte> swampCells)
    {
        polygonFlagsBitset = ReadOnlySpan<byte>.Empty;
        swampCells = ReadOnlySpan<byte>.Empty;
        if (offset < 0 || offset + 4 > data.Length
            || data[offset] != (byte)'S'
            || data[offset + 1] != (byte)'W'
            || data[offset + 2] != (byte)'P'
            || data[offset + 3] != (byte)'1')
        {
            return false;
        }

        offset += 4;
        if (offset + 4 > data.Length)
        {
            return false;
        }

        int polyFlagsLen = System.Buffers.Binary.BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset, 4));
        offset += 4;
        if (polyFlagsLen < 0 || offset + polyFlagsLen + 4 > data.Length)
        {
            return false;
        }

        ReadOnlySpan<byte> flagsSlice = data.Slice(offset, polyFlagsLen);
        offset += polyFlagsLen;
        int cellLen = System.Buffers.Binary.BinaryPrimitives.ReadInt32LittleEndian(data.Slice(offset, 4));
        offset += 4;
        if (cellLen < 0 || offset + cellLen > data.Length || (expectedCellBytes > 0 && cellLen != expectedCellBytes))
        {
            return false;
        }

        polygonFlagsBitset = flagsSlice;
        swampCells = data.Slice(offset, cellLen);
        return true;
    }

    public static bool IsPolygonSwamp(ReadOnlySpan<byte> polygonFlagsBitset, int polygonIndex)
    {
        if (polygonIndex < 0)
        {
            return false;
        }

        int byteIndex = polygonIndex >> 3;
        return byteIndex < polygonFlagsBitset.Length
            && (polygonFlagsBitset[byteIndex] & (1 << (7 - (polygonIndex & 7)))) != 0;
    }

    /// <summary>
    /// Parses an optional trailing <c>SWP1</c> block starting at <paramref name="offset"/>
    /// in an uncompressed <c>ISF1</c> forest tile buffer. Returns false (absent = off)
    /// when no valid <c>SWP1</c> block is present.
    /// </summary>
    public static bool TryReadSwampExtension(
        ReadOnlySpan<byte> data,
        int offset,
        int polygonCount,
        int expectedCellBytes,
        out bool[] polygonIsSwamp,
        out byte[] swampCells)
    {
        if (!TryReadSwampExtension(
                data,
                offset,
                expectedCellBytes,
                out ReadOnlySpan<byte> flagsBitset,
                out ReadOnlySpan<byte> cellsSpan))
        {
            polygonIsSwamp = Array.Empty<bool>();
            swampCells = Array.Empty<byte>();
            return false;
        }

        var flags = new bool[Math.Max(0, polygonCount)];
        for (int i = 0; i < flags.Length; i++)
        {
            flags[i] = IsPolygonSwamp(flagsBitset, i);
        }

        polygonIsSwamp = flags;
        swampCells = cellsSpan.ToArray();
        return true;
    }
}

/// <summary>
/// Per-zone forest canopy manifest descriptor pairing a regional <see cref="ForestCanopyManifest"/>
/// with its native CRS and default main square half-extent (ADR-0076, Spec 0192).
/// </summary>
public sealed record ForestCanopyZoneEntry(
    string ZoneId,
    string Crs,
    double MainHalfExtent,
    ForestCanopyManifest Manifest);

/// <summary>
/// Additive multi-zone canopy lookup catalog preserving legacy single-zone 1–2 texture
/// <see cref="ForestCanopyManifest"/> behavior while supporting multiple native-CRS zones.
/// </summary>
public sealed class MultiZoneCanopyCatalog
{
    private readonly List<ForestCanopyZoneEntry> _entries = new();

    public int Count => _entries.Count;
    public IReadOnlyList<ForestCanopyZoneEntry> Entries => _entries;

    public void AddOrReplace(ForestCanopyZoneEntry entry)
    {
        ArgumentNullException.ThrowIfNull(entry);
        if (string.IsNullOrWhiteSpace(entry.ZoneId))
        {
            throw new ArgumentException("Canopy zone id must not be empty.", nameof(entry));
        }

        if (string.IsNullOrWhiteSpace(entry.Crs))
        {
            throw new ArgumentException($"Canopy zone '{entry.ZoneId}' must declare a CRS.", nameof(entry));
        }

        if (!double.IsFinite(entry.MainHalfExtent) || entry.MainHalfExtent <= 0.0)
        {
            throw new ArgumentOutOfRangeException(
                nameof(entry),
                $"Canopy zone '{entry.ZoneId}' must have a positive finite MainHalfExtent.");
        }

        for (int i = 0; i < _entries.Count; i++)
        {
            if (string.Equals(_entries[i].ZoneId, entry.ZoneId, StringComparison.OrdinalIgnoreCase))
            {
                _entries[i] = entry;
                return;
            }
        }

        _entries.Add(entry);
    }

    public bool TryGetZone(string? zoneId, out ForestCanopyZoneEntry? entry)
    {
        if (!string.IsNullOrWhiteSpace(zoneId))
        {
            for (int i = 0; i < _entries.Count; i++)
            {
                if (string.Equals(_entries[i].ZoneId, zoneId, StringComparison.OrdinalIgnoreCase))
                {
                    entry = _entries[i];
                    return true;
                }
            }
        }

        entry = null;
        return false;
    }

    public int SelectPage(
        string? zoneId,
        double east,
        double north,
        bool isGlobe,
        out double u,
        out double v)
    {
        if (!TryGetZone(zoneId, out ForestCanopyZoneEntry? entry) || entry is null)
        {
            u = 0.0;
            v = 0.0;
            return -1;
        }

        return entry.Manifest.SelectPage(east, north, entry.MainHalfExtent, isGlobe, out u, out v);
    }

    public int SelectPage(
        double east,
        double north,
        string? crs,
        bool isGlobe,
        out string? matchedZoneId,
        out double u,
        out double v)
    {
        if (!string.IsNullOrWhiteSpace(crs))
        {
            for (int i = 0; i < _entries.Count; i++)
            {
                ForestCanopyZoneEntry entry = _entries[i];
                if (!string.Equals(entry.Crs, crs, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                int page = entry.Manifest.SelectPage(east, north, entry.MainHalfExtent, isGlobe, out u, out v);
                if (page >= 0)
                {
                    matchedZoneId = entry.ZoneId;
                    return page;
                }
            }
        }

        matchedZoneId = null;
        u = 0.0;
        v = 0.0;
        return -1;
    }
}
