using System;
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
