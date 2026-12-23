using System;
using System.Collections.Generic;
using System.IO;
using Godot;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class StructureStreamer
{
    /// <summary>Lines whose ends are this close are the same road, cut at a junction or cell border.</summary>
    private const double RoadJointM = 1.5;

    /// <summary>Cosine of the sharpest turn a route takes from one line to the next (35 degrees).</summary>
    private const double RoadJointMinCos = 0.82;

    private readonly record struct MappedRoad(StructureCell.Line Line, double OriginEast, double OriginNorth)
    {
        public int Last => Line.Points.Length / 2 - 1;
        public (double E, double N) Point(int i) =>
            (OriginEast + Line.Points[i * 2], OriginNorth + Line.Points[i * 2 + 1]);
    }

    /// <summary>
    /// Vehicle route along the mapped road nearest to a point that runs on for at least
    /// <paramref name="minLengthM"/> without a bridge and without a house within
    /// <paramref name="openM"/> metres. Reads cell files, so call it while loading.
    /// </summary>
    internal bool TryBuildRoadRoute(double east, double north, double radiusM, double minLengthM,
        double minWidthM, double openM, double speedLimitMs, List<RoadEdgeSpan> route)
    {
        route.Clear();
        var houses = new List<(double E, double N)>();
        List<MappedRoad> roads = ReadRoads(east, north, radiusM, minWidthM, houses);
        roads.RemoveAll(road => NearHouse(road, houses, openM));
        var tried = new HashSet<int>();
        while (tried.Count < roads.Count)
        {
            int seed = -1;
            double nearest = double.PositiveInfinity;
            for (int i = 0; i < roads.Count; i++)
            {
                (double e, double n) = roads[i].Point(roads[i].Last / 2);
                double distance = (e - east) * (e - east) + (n - north) * (n - north);
                if (!tried.Contains(i) && distance < nearest)
                {
                    (seed, nearest) = (i, distance);
                }
            }

            var used = new HashSet<int> { seed };
            var chain = new LinkedList<(int Road, bool Reversed)>();
            chain.AddFirst((seed, false));
            double length = Length(roads[seed]);
            // Grow both ends in turn so the seed, near the wanted point, stays in the middle.
            for (bool grown = true; grown && length < minLengthM * 1.5;)
            {
                grown = Extend(roads, chain, used, atEnd: true, ref length)
                    | Extend(roads, chain, used, atEnd: false, ref length);
            }

            tried.UnionWith(used);
            if (length < minLengthM)
            {
                continue;
            }

            foreach ((int index, bool reversed) in chain)
            {
                MappedRoad road = roads[index];
                float[] points = road.Line.Points;
                if (reversed)
                {
                    points = new float[points.Length];
                    for (int i = 0; i <= road.Last; i++)
                    {
                        points[i * 2] = road.Line.Points[(road.Last - i) * 2];
                        points[i * 2 + 1] = road.Line.Points[(road.Last - i) * 2 + 1];
                    }
                }

                RoadRoute.Append(route, _map, points, road.OriginEast, road.OriginNorth,
                    road.Line.Width, StructureNetwork.Lift(road.Line.Kind), speedLimitMs);
            }

            return true;
        }

        return false;
    }

    private static bool NearHouse(in MappedRoad road, List<(double E, double N)> houses, double openM)
    {
        for (int i = 0; i < road.Last; i++)
        {
            (double e0, double n0) = road.Point(i);
            (double e1, double n1) = road.Point(i + 1);
            double de = e1 - e0, dn = n1 - n0, lengthSq = Math.Max(de * de + dn * dn, 1e-6);
            foreach ((double e, double n) in houses)
            {
                double t = Math.Clamp(((e - e0) * de + (n - n0) * dn) / lengthSq, 0.0, 1.0);
                double x = e - e0 - t * de, y = n - n0 - t * dn;
                if (x * x + y * y < openM * openM)
                {
                    return true;
                }
            }
        }

        return false;
    }

    private List<MappedRoad> ReadRoads(double east, double north, double radiusM, double minWidthM,
        List<(double E, double N)> houses)
    {
        var roads = new List<MappedRoad>();
        int x0 = (int)Math.Floor((east - radiusM) / _cellSize), x1 = (int)Math.Floor((east + radiusM) / _cellSize);
        int y0 = (int)Math.Floor((north - radiusM) / _cellSize), y1 = (int)Math.Floor((north + radiusM) / _cellSize);
        for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++)
        {
            if (!_cellCatalog.TryGetEntries(StructureObstacleField.MakeKey(x, y),
                    out ReadOnlySpan<CompactStructureCatalog.EntryRef> entries))
            {
                continue;
            }

            foreach (CompactStructureCatalog.EntryRef entry in entries)
            {
                CompactStructureCatalog.EntryRef e = entry;
                string path = $"{_regions[e.RegionIndex].Directory}/{_cellCatalog.ResolveRelativePath(in e, false)}";
                byte[]? bytes = ReadStructureFileBytes(path);
                if (bytes is null || bytes.Length == 0)
                {
                    continue;
                }

                StructureCell.Data data = StructureCell.Decode(bytes);
                foreach (StructureCell.Record house in data.Records)
                {
                    houses.Add((x * _cellSize + house.East, y * _cellSize + house.North));
                }

                foreach (StructureCell.Mesh house in data.Meshes)
                {
                    if (house.Points.Length >= 2)
                    {
                        houses.Add((x * _cellSize + house.Points[0], y * _cellSize + house.Points[1]));
                    }
                }

                foreach (StructureCell.Line line in data.Lines)
                {
                    bool bridge = (line.Flags & StructureCell.LineBridge) != 0
                        && line.Bridge != StructureCell.Bridge.None;
                    if (!line.IsRail && !bridge && line.Width >= minWidthM && line.Points.Length >= 4
                        && !LineInClearZone(line, x * _cellSize, y * _cellSize))
                    {
                        roads.Add(new MappedRoad(line, x * _cellSize, y * _cellSize));
                    }
                }
            }
        }

        return roads;
    }

    private static double Length(in MappedRoad road)
    {
        double length = 0.0;
        for (int i = 0; i < road.Last; i++)
        {
            (double e0, double n0) = road.Point(i);
            (double e1, double n1) = road.Point(i + 1);
            length += Math.Sqrt((e1 - e0) * (e1 - e0) + (n1 - n0) * (n1 - n0));
        }

        return length;
    }

    /// <summary>Adds the road that carries on most nearly straight; false at a dead end or sharp turn.</summary>
    private static bool Extend(List<MappedRoad> roads, LinkedList<(int Road, bool Reversed)> chain,
        HashSet<int> used, bool atEnd, ref double length)
    {
        (int index, bool reversed) = atEnd ? chain.Last!.Value : chain.First!.Value;
        // The free end of the chain is the line's last point when both flags agree.
        (double endE, double endN, double outE, double outN) = Leave(roads[index], atLast: atEnd != reversed);
        int best = -1;
        bool bestFromLast = false;
        double bestCos = RoadJointMinCos;
        for (int i = 0; i < roads.Count; i++)
        {
            if (used.Contains(i))
            {
                continue;
            }

            foreach (bool atLast in stackalloc[] { false, true })
            {
                (double e, double n, double backE, double backN) = Leave(roads[i], atLast);
                double cos = -(outE * backE + outN * backN);
                if ((e - endE) * (e - endE) + (n - endN) * (n - endN) <= RoadJointM * RoadJointM && cos > bestCos)
                {
                    (best, bestFromLast, bestCos) = (i, atLast, cos);
                }
            }
        }

        if (best < 0)
        {
            return false;
        }

        used.Add(best);
        length += Length(roads[best]);
        // At the end the new road must start at the joint; at the front it must finish there.
        if (atEnd)
        {
            chain.AddLast((best, bestFromLast));
        }
        else
        {
            chain.AddFirst((best, !bestFromLast));
        }

        return true;
    }

    /// <summary>An end point of a road and the unit direction pointing out of the road there.</summary>
    private static (double E, double N, double OutE, double OutN) Leave(in MappedRoad road, bool atLast)
    {
        (double e, double n) = road.Point(atLast ? road.Last : 0);
        (double e1, double n1) = road.Point(atLast ? road.Last - 1 : 1);
        double de = e - e1, dn = n - n1, length = Math.Max(Math.Sqrt(de * de + dn * dn), 1e-6);
        return (e, n, de / length, dn / length);
    }
}
