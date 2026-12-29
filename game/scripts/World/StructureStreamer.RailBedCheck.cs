using System;
using System.Collections.Generic;
using System.IO;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>Rail ribbons measured against the terrain triangles actually drawn (spec 0069).</summary>
internal sealed class RailBedReport
{
    public static readonly int[] TerrainSteps = { 25, 50, 100, 200 };

    public int Cells;
    public int Samples;
    public int BridgeSamples;
    public int RibbonVertices;
    public double BuildMs;
    public double SlowestLineMs;
    /// <summary>Height above the finest terrain, bridge decks left out.</summary>
    public readonly List<double> Clearances = new();
    public double HighestM;
    public double HighestEast;
    public double HighestNorth;
    /// <summary>Ribbon samples below mapped water, bridge decks left out.</summary>
    public int UnderWater;
    public double DeepestM;
    public double DeepestEast;
    public double DeepestNorth;
    public double WorstBuriedM;
    public double WorstEast;
    public double WorstNorth;
    /// <summary>Samples below the drawn terrain, per terrain LOD step.</summary>
    public readonly int[] Buried = new int[TerrainSteps.Length];
    public readonly List<double>[] Depths = { new(), new(), new(), new() };
    /// <summary>Ribbon surface points (east, north, height) bucketed by 4 m cell.</summary>
    public readonly Dictionary<(int, int), List<(double E, double N, double Y)>> Surface = new();
}

public sealed partial class StructureStreamer
{
    /// <summary>Builds the real network meshes around a point and compares rails with the terrain mesh.</summary>
    internal void MeasureRailBed(double east, double north, double radiusMeters, bool block,
        Func<double, double, int, double> renderedTerrain, RailBedReport report, bool roads = false)
    {
        double size = block ? _blockSize : _cellSize;
        CompactStructureCatalog catalog = block ? _blockCatalog : _cellCatalog;
        int x0 = (int)Math.Floor((east - radiusMeters) / size), x1 = (int)Math.Floor((east + radiusMeters) / size);
        int y0 = (int)Math.Floor((north - radiusMeters) / size), y1 = (int)Math.Floor((north + radiusMeters) / size);
        for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++)
        {
            long catalogKey = block ? Key(Kind.Block, x, y) : StructureObstacleField.MakeKey(x, y);
            if (!catalog.TryGetEntries(catalogKey,
                    out ReadOnlySpan<CompactStructureCatalog.EntryRef> entries))
            {
                continue;
            }

            foreach (CompactStructureCatalog.EntryRef entry in entries)
            {
                CompactStructureCatalog.EntryRef e = entry;
                string path = $"{_regions[e.RegionIndex].Directory}/{catalog.ResolveRelativePath(in e, block)}";
                StructureCell.Data data = StructureCell.Decode(File.ReadAllBytes(ProjectSettings.GlobalizePath(path)));
                report.Cells++;
                MeasureRailLines(data, x * size, y * size, size, block, renderedTerrain, report, roads);
            }
        }
    }

    private void MeasureRailLines(StructureCell.Data data, double originEast, double originNorth, double size,
        bool block, Func<double, double, int, double> renderedTerrain, RailBedReport report, bool measureRoads)
    {
        var frame = new StructureNetwork.Frame(originEast, originNorth, originEast + size / 2, originNorth + size / 2);
        foreach (StructureCell.Line line in data.Lines)
        {
            if (line.IsRail == measureRoads || LineInClearZone(line, originEast, originNorth))
            {
                continue;
            }

            // Bridge meshes also hold piers and trusses; only their track-coloured deck counts.
            NetMesh roads = new(), bridges = new();
            long buildStart = System.Diagnostics.Stopwatch.GetTimestamp();
            StructureNetwork.AddLine(roads, bridges, line, frame, _map, isBlock: block);
            double buildMs = System.Diagnostics.Stopwatch.GetElapsedTime(buildStart).TotalMilliseconds;
            report.BuildMs += buildMs;
            report.SlowestLineMs = Math.Max(report.SlowestLineMs, buildMs);
            for (int v = 0; v + 2 < bridges.Count; v += 3)
            {
                if (StructureNetwork.IsSurfaceDeck(bridges.Colors[v], line.IsRail))
                {
                    report.BridgeSamples++;
                    MeasureTriangle(bridges.Vertices[v], bridges.Vertices[v + 1], bridges.Vertices[v + 2],
                        frame, renderedTerrain, report, onBridge: true);
                }
            }

            report.RibbonVertices += roads.Count;
            for (int v = 0; v + 2 < roads.Count; v += 3)
            {
                if (!StructureNetwork.IsSurfaceDeck(roads.Colors[v], line.IsRail))
                {
                    continue; // culvert walls belong in the ground
                }

                MeasureTriangle(roads.Vertices[v], roads.Vertices[v + 1], roads.Vertices[v + 2],
                    frame, renderedTerrain, report, onBridge: false);
            }
        }
    }

    private void MeasureTriangle(Vector3 a, Vector3 b, Vector3 c, in StructureNetwork.Frame frame,
        Func<double, double, int, double> renderedTerrain, RailBedReport report, bool onBridge)
    {
        float longest = Math.Max(a.DistanceTo(b), Math.Max(b.DistanceTo(c), c.DistanceTo(a)));
        int n = Math.Clamp((int)Math.Ceiling(longest / 2.0f), 2, 160);
        for (int i = 0; i <= n; i++)
        for (int j = 0; j <= 2; j++)
        {
            // Fan samples along the long edges; the ribbon is only a few metres wide.
            Vector3 p = a.Lerp(b, (float)i / n).Lerp(a.Lerp(c, (float)i / n), j * 0.5f);
            double e = frame.CentreEast + p.X, no = frame.CentreNorth - p.Z;
            report.Samples++;
            if (!onBridge && (_map as IMappedWater)?.TryGetMappedWater(e, no, out double water) == true && water > p.Y)
            {
                report.UnderWater++;
                if (water - p.Y > report.DeepestM)
                {
                    (report.DeepestM, report.DeepestEast, report.DeepestNorth) = (water - p.Y, e, no);
                }
            }

            for (int k = 0; k < RailBedReport.TerrainSteps.Length; k++)
            {
                double depth = renderedTerrain(e, no, RailBedReport.TerrainSteps[k]) - p.Y;
                report.Depths[k].Add(depth);
                if (depth > 0.0)
                {
                    report.Buried[k]++;
                }

                if (k == 0 && !onBridge)
                {
                    report.Clearances.Add(-depth);
                    if (-depth > report.HighestM)
                    {
                        (report.HighestM, report.HighestEast, report.HighestNorth) = (-depth, e, no);
                    }
                }

                if (k == 0 && depth > report.WorstBuriedM)
                {
                    (report.WorstBuriedM, report.WorstEast, report.WorstNorth) = (depth, e, no);
                }
            }

            var key = ((int)Math.Floor(e / 4.0), (int)Math.Floor(no / 4.0));
            if (!report.Surface.TryGetValue(key, out var bucket))
            {
                report.Surface[key] = bucket = new List<(double, double, double)>();
            }
            bucket.Add((e, no, p.Y));
        }
    }
}
