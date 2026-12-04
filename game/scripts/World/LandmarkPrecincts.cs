namespace IronSkies.Game.World;

using System;
using System.Collections.Generic;
using IronSkies.FlightModel.World;

// Exclusions indexed in the unre-based simulation grid.
internal sealed class LandmarkPrecincts : IStructureBuildingFilter
{
    private const double CellSize = 512.0;
    private readonly Dictionary<(int, int), List<(double E, double N)[]>> _cells = new();
    public int Count { get; private set; }

    public bool Add((double E, double N)[] ring)
    {
        if (ring.Length < 3)
            return false;

        double minE = double.PositiveInfinity, minN = double.PositiveInfinity;
        double maxE = double.NegativeInfinity, maxN = double.NegativeInfinity;
        foreach (var (e, n) in ring)
        {
            if (!double.IsFinite(e) || !double.IsFinite(n))
                return false;
            minE = Math.Min(e, minE);
            maxE = Math.Max(e, maxE);
            minN = Math.Min(n, minN);
            maxN = Math.Max(n, maxN);
        }

        double area = 0;
        for (int i = 0, j = ring.Length - 1; i < ring.Length; j = i++)
            area += (ring[j].E - minE) * (ring[i].N - minN)
                - (ring[i].E - minE) * (ring[j].N - minN);
        if (area == 0 || maxE - minE > 2000 || maxN - minN > 2000)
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
        if (_cells.Count == 0 || !_cells.TryGetValue((Cell(east), Cell(north)), out var precincts))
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

    private static int Cell(double metres) => (int)Math.Floor(metres / CellSize);
}
