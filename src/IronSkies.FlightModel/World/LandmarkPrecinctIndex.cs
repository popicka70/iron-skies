using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Spatial index of authored landmark exclusion polygons in the unre-based
/// simulation grid.
/// </summary>
public sealed class LandmarkPrecinctIndex : IStructureBuildingFilter
{
    public const double CellSize = 512.0;

    /// <summary>
    /// Maximum bounding-box span along either axis (metres). Multi-kilometre bridges
    /// and city-wall circuits (e.g. Forth Bridge ~2.5 km) exceed the legacy 2 km cap,
    /// while still rejecting corrupted coordinates that would blow up the 512 m cell grid.
    /// </summary>
    public const double MaxSpanMeters = 16_000.0;

    /// <summary>
    /// Maximum absolute coordinate magnitude (metres) so <see cref="Cell"/> cannot
    /// overflow 32-bit integers on malformed inputs.
    /// </summary>
    public const double MaxCoordMeters = 20_000_000.0;

    private readonly Dictionary<(int, int), List<(double E, double N)[]>> _cells = new();

    public int Count { get; private set; }

    public bool Add((double E, double N)[] ring)
    {
        if (ring is null || ring.Length < 3)
            return false;

        double minE = double.PositiveInfinity, minN = double.PositiveInfinity;
        double maxE = double.NegativeInfinity, maxN = double.NegativeInfinity;
        foreach (var (e, n) in ring)
        {
            if (!double.IsFinite(e) || !double.IsFinite(n)
                || System.Math.Abs(e) > MaxCoordMeters || System.Math.Abs(n) > MaxCoordMeters)
                return false;
            minE = System.Math.Min(e, minE);
            maxE = System.Math.Max(e, maxE);
            minN = System.Math.Min(n, minN);
            maxN = System.Math.Max(n, maxN);
        }

        if (maxE - minE > MaxSpanMeters || maxN - minN > MaxSpanMeters)
            return false;

        double area = 0;
        for (int i = 0, j = ring.Length - 1; i < ring.Length; j = i++)
            area += (ring[j].E - minE) * (ring[i].N - minN)
                - (ring[i].E - minE) * (ring[j].N - minN);
        if (area == 0)
            return false;

        for (int x = Cell(minE); x <= Cell(maxE); x++)
        {
            for (int y = Cell(minN); y <= Cell(maxN); y++)
            {
                if (!_cells.TryGetValue((x, y), out var precincts))
                    _cells.Add((x, y), precincts = new());
                precincts.Add(ring);
            }
        }
        Count++;
        return true;
    }

    public bool Contains(double east, double north)
    {
        if (_cells.Count == 0 || !double.IsFinite(east) || !double.IsFinite(north)
            || System.Math.Abs(east) > MaxCoordMeters || System.Math.Abs(north) > MaxCoordMeters
            || !_cells.TryGetValue((Cell(east), Cell(north)), out var precincts))
            return false;

        foreach (var ring in precincts)
        {
            bool inside = false;
            for (int i = 0, j = ring.Length - 1; i < ring.Length; j = i++)
            {
                var (ax, ay) = ring[j];
                var (bx, by) = ring[i];
                if ((ay > north) != (by > north)
                    && east < ax + (north - ay) * (bx - ax) / (by - ay))
                    inside = !inside;
            }
            if (inside)
                return true;
        }
        return false;
    }

    public bool ContainsFootprintCentre(float[] points, int outerCount, double east, double north)
    {
        if (_cells.Count == 0)
            return false;

        double area = 0, e = 0, n = 0, sumE = 0, sumN = 0;
        double originE = points[0], originN = points[1];
        for (int i = 0, j = outerCount - 1; i < outerCount; j = i++)
        {
            double ax = points[2 * j] - originE, ay = points[2 * j + 1] - originN;
            double bx = points[2 * i] - originE, by = points[2 * i + 1] - originN;
            double cross = ax * by - ay * bx;
            area += cross;
            e += (ax + bx) * cross;
            n += (ay + by) * cross;
            sumE += bx;
            sumN += by;
        }
        return area != 0
            ? Contains(east + originE + e / (3 * area), north + originN + n / (3 * area))
            : Contains(east + originE + sumE / outerCount, north + originN + sumN / outerCount);
    }

    private static int Cell(double metres) => (int)System.Math.Floor(metres / CellSize);
}
