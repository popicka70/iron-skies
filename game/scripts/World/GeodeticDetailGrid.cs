using System;

namespace IronSkies.Game.World;

/// <summary>
/// Pure-C# addressing helper for the optional 0.5° geodetic detail ortho tier
/// (<c>rgb3600</c>: 1800×1800 JPEG per 0.5° cell = 3,600 px/degree, ≈31 m N–S).
/// A 2×2 window centred on the nearest 0.5° corner covers 1°×1° (3600×3600 px),
/// keeping the camera at least 0.25° (≈18–28 km) from the window boundary.
/// Absent pages stay masked off and feather smoothly back to <c>rgb900</c>.
/// </summary>
public static class GeodeticDetailGrid
{
    public const int SubdivisionsPerDegree = 2;
    public const int HalfDegPeriod = 360 * SubdivisionsPerDegree;
    public const int HalfDegMin = -180 * SubdivisionsPerDegree;
    public const int PagePixels = 1800;
    public const int WindowSide = 2;
    public const int AtlasPixels = PagePixels * WindowSide;

    public readonly record struct Corner(int EastHalfDeg, int NorthHalfDeg);

    public readonly record struct Cell(int WestHalfDeg, int SouthHalfDeg)
    {
        public string FileName => $"{WestHalfDeg}_{SouthHalfDeg}.jpg.bin";
    }

    /// <summary>
    /// Wraps a half-degree longitude index into <c>[-360, 359]</c> (<c>[-180.0°, +179.5°]</c>).
    /// </summary>
    public static int WrapHalfDeg(int h) =>
        ((h - HalfDegMin) % HalfDegPeriod + HalfDegPeriod) % HalfDegPeriod + HalfDegMin;

    public static Corner NearestCorner(double longitudeDeg, double latitudeDeg) =>
        new(WrapHalfDeg((int)Math.Round(longitudeDeg * SubdivisionsPerDegree, MidpointRounding.AwayFromZero)),
            (int)Math.Round(latitudeDeg * SubdivisionsPerDegree, MidpointRounding.AwayFromZero));

    /// <summary>
    /// Returns the 2×2 cell at row <paramref name="row"/> (0 = north, 1 = south)
    /// and column <paramref name="col"/> (0 = west, 1 = east) in the atlas,
    /// wrapped across the ±180° antimeridian.
    /// </summary>
    public static Cell WindowCell(Corner corner, int col, int row) =>
        new(WrapHalfDeg(corner.EastHalfDeg - 1 + col), corner.NorthHalfDeg - row);

    public static int CellBit(int col, int row) => 1 << (row * WindowSide + col);

    /// <summary>
    /// Shader rect matching <c>geo_near_rect</c>: (westDeg, -northDeg, widthDeg, heightDeg).
    /// </summary>
    public static (float West, float NegNorth, float Width, float Height) WindowShaderRect(Corner corner)
    {
        float west = (corner.EastHalfDeg - 1) / (float)SubdivisionsPerDegree;
        float north = (corner.NorthHalfDeg + 1) / (float)SubdivisionsPerDegree;
        float span = WindowSide / (float)SubdivisionsPerDegree;
        return (west, -north, span, span);
    }

    /// <summary>
    /// Shader rect unwrapped by whole 360° turns so its centre sits within ±180° of
    /// <paramref name="focusLongitudeDeg"/> across the antimeridian.
    /// </summary>
    public static (float West, float NegNorth, float Width, float Height) WindowShaderRect(
        Corner corner, double focusLongitudeDeg)
    {
        double centerLon = corner.EastHalfDeg / (double)SubdivisionsPerDegree;
        double turns = Math.Round((focusLongitudeDeg - centerLon) / 360.0);
        float west = (float)((corner.EastHalfDeg - 1) / (double)SubdivisionsPerDegree + turns * 360.0);
        float north = (corner.NorthHalfDeg + 1) / (float)SubdivisionsPerDegree;
        float span = WindowSide / (float)SubdivisionsPerDegree;
        return (west, -north, span, span);
    }

    /// <summary>
    /// Maps a geographic point into [0, 1]^2 atlas UV and identifies which 2×2 bit covers it.
    /// Handles ±180° antimeridian wrapping seamlessly.
    /// Returns false when outside the window or when that cell's bit is absent from <paramref name="mask"/>.
    /// </summary>
    public static bool TrySampleCell(
        Corner corner, int mask, double longitudeDeg, double latitudeDeg,
        out double u, out double v, out int col, out int row)
    {
        (float west, float negNorth, float width, float height) = WindowShaderRect(corner);
        double centerLon = corner.EastHalfDeg / (double)SubdivisionsPerDegree;
        double deltaLon = (((longitudeDeg - centerLon) + 180.0) % 360.0 + 360.0) % 360.0 - 180.0;
        double unwrappedLon = centerLon + deltaLon;
        u = (unwrappedLon - west) / width;
        v = (-latitudeDeg - negNorth) / height;
        if (u < 0.0 || u >= 1.0 || v < 0.0 || v >= 1.0)
        {
            col = -1;
            row = -1;
            return false;
        }

        col = (int)Math.Floor(u * WindowSide);
        row = (int)Math.Floor(v * WindowSide);
        return (mask & CellBit(col, row)) != 0;
    }
}
