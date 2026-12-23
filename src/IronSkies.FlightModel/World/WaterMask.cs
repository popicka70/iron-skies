using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Text.Json;

namespace IronSkies.FlightModel.World;

/// <summary>Three-state correction grid used to decide land from water.</summary>
public enum WaterClass : byte
{
    Unknown = 0,
    Land = 1,
    Water = 2,
}

/// <summary>
/// Sea/water correction mask (spec 0010, "Below-sea-level land").
///
/// The height sets store real negative heights for the Dutch polders, the Fens
/// and Romney Marsh, but also for the sea floor. Height alone cannot decide:
/// a polder at -5 m is dry land, the IJsselmeer at -1 m is water. This mask
/// reads the same committed JSON as <c>tools/mapgen/water_mask.py</c>, so the
/// runtime and the offline structure estimates use one definition.
///
/// Only cells inside the mask box are classified. Outside it (and in unknown
/// cells) the caller falls back to the historic height rule.
/// </summary>
public sealed class WaterMask
{
    private sealed class Override
    {
        public required string Name { get; init; }
        public required double[] Ring { get; init; }       // x, y pairs
    }

    private readonly byte[] _cells;
    private readonly Override[] _overrides;

    private WaterMask(
        string id, double cellSize, double west, double south, double east,
        double north, int width, int height, byte[] cells, Override[] overrides)
    {
        Id = id;
        CellSize = cellSize;
        West = west;
        South = south;
        East = east;
        North = north;
        Width = width;
        Height = height;
        _cells = cells;
        _overrides = overrides;
    }

    public string Id { get; }
    public double CellSize { get; }
    public double West { get; }
    public double South { get; }
    public double East { get; }
    public double North { get; }
    public int Width { get; }
    public int Height { get; }
    public IReadOnlyList<byte> Cells => _cells;
    public ReadOnlySpan<byte> CellsSpan => _cells;
    public int OverrideCount => _overrides.Length;

    public static WaterMask FromJson(string json)
    {
        using JsonDocument document = JsonDocument.Parse(json);
        JsonElement root = document.RootElement;
        string id = root.TryGetProperty("id", out JsonElement idElement)
            ? idElement.GetString() ?? "" : "";
        double cellSize = root.GetProperty("cellSizeMeters").GetDouble();
        JsonElement bounds = root.GetProperty("boundsLocalMeters");
        double west = bounds[0].GetDouble();
        double south = bounds[1].GetDouble();
        double east = bounds[2].GetDouble();
        double north = bounds[3].GetDouble();
        int width = root.GetProperty("width").GetInt32();
        int height = root.GetProperty("height").GetInt32();

        byte[] compressed = Convert.FromBase64String(
            root.GetProperty("data").GetString()
            ?? throw new InvalidDataException("water mask has no data"));
        using var input = new MemoryStream(compressed);
        using var zlib = new ZLibStream(input, CompressionMode.Decompress);
        using var output = new MemoryStream();
        zlib.CopyTo(output);
        byte[] cells = output.ToArray();
        if (cells.Length != width * height)
        {
            throw new InvalidDataException(
                $"water mask {id}: {cells.Length} cells, expected {width * height}");
        }

        var overrides = new List<Override>();
        if (root.TryGetProperty("overrides", out JsonElement overrideArray))
        {
            foreach (JsonElement item in overrideArray.EnumerateArray())
            {
                if (!item.TryGetProperty("kind", out JsonElement kind)
                    || kind.GetString() != "water")
                {
                    continue;
                }

                if (!item.TryGetProperty("ringLocalMeters", out JsonElement ring)
                    || ring.GetArrayLength() < 3)
                {
                    continue;
                }

                var points = new double[ring.GetArrayLength() * 2];
                int index = 0;
                foreach (JsonElement point in ring.EnumerateArray())
                {
                    points[index++] = point[0].GetDouble();
                    points[index++] = point[1].GetDouble();
                }

                overrides.Add(new Override
                {
                    Name = item.TryGetProperty("name", out JsonElement name)
                        ? name.GetString() ?? "override" : "override",
                    Ring = points,
                });
            }
        }

        return new WaterMask(
            id, cellSize, west, south, east, north, width, height, cells,
            overrides.ToArray());
    }

    public bool Covers(double east, double north) =>
        east >= West && east < East && north >= South && north < North;

    public WaterClass ClassAt(double east, double north)
    {
        foreach (Override item in _overrides)
        {
            if (Inside(item.Ring, east, north))
            {
                return WaterClass.Water;
            }
        }

        if (!Covers(east, north))
        {
            return WaterClass.Unknown;
        }

        int col = (int)((east - West) / CellSize);
        int row = (int)((North - north) / CellSize);
        col = System.Math.Clamp(col, 0, Width - 1);
        row = System.Math.Clamp(row, 0, Height - 1);
        return (WaterClass)_cells[row * Width + col];
    }

    /// <summary>
    /// True when the point and all 4 cardinal neighbours are classified as Land.
    /// Used to distinguish interior polder basins from 125 m coastal boundary cells.
    /// </summary>
    public bool IsInteriorLand(double east, double north)
    {
        if (!Covers(east, north))
        {
            return false;
        }

        int col = System.Math.Clamp((int)((east - West) / CellSize), 0, Width - 1);
        int row = System.Math.Clamp((int)((North - north) / CellSize), 0, Height - 1);
        if (col <= 0 || col + 1 >= Width || row <= 0 || row + 1 >= Height)
        {
            return false;
        }

        int idx = row * Width + col;
        const byte land = (byte)WaterClass.Land;
        if (_cells[idx] != land
            || _cells[idx - 1] != land
            || _cells[idx + 1] != land
            || _cells[idx - Width] != land
            || _cells[idx + Width] != land)
        {
            return false;
        }

        foreach (Override item in _overrides)
        {
            if (Inside(item.Ring, east, north))
            {
                return false;
            }
        }

        return true;
    }

    /// <summary>
    /// Mesh-building water test: preserves dry below-sea-level polders while avoiding
    /// 125 m coastal boundary overhang over 0 m harbour/estuary water.
    /// </summary>
    public bool IsWaterForMesh(double east, double north, double height,
        double fallbackLevel = 0.5)
    {
        WaterClass waterClass = ClassAt(east, north);
        if (waterClass == WaterClass.Water)
        {
            return true;
        }

        if (waterClass == WaterClass.Land)
        {
            if (height > fallbackLevel)
            {
                return false;
            }

            return height >= -0.15 && !IsInteriorLand(east, north);
        }

        return height <= fallbackLevel;
    }

    /// <summary>
    /// True when the point is water. Land stays land even below 0 m; unknown
    /// points use the historic height rule (at or below 0.5 m is water).
    /// </summary>
    public bool IsWater(double east, double north, double height,
        double fallbackLevel = 0.5)
    {
        WaterClass waterClass = ClassAt(east, north);
        return waterClass switch
        {
            WaterClass.Water => true,
            WaterClass.Land => false,
            _ => height <= fallbackLevel,
        };
    }

    private static bool Inside(double[] ring, double x, double y)
    {
        bool inside = false;
        int count = ring.Length / 2;
        int j = count - 1;
        for (int i = 0; i < count; i++)
        {
            double xi = ring[i * 2];
            double yi = ring[i * 2 + 1];
            double xj = ring[j * 2];
            double yj = ring[j * 2 + 1];
            if ((yi > y) != (yj > y)
                && x < (xj - xi) * (y - yi) / (yj - yi) + xi)
            {
                inside = !inside;
            }

            j = i;
        }

        return inside;
    }
}
