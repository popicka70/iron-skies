using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// <c>--rail-bed-check</c> (spec 0069): measures every rail ribbon around a set of places
/// against the terrain triangles as drawn, and the train wheel line against the rails.
/// <c>--rail-bed-at E,N[;E,N...]</c> picks other places.
/// </summary>
public partial class Main : Node3D
{
    private const double RailBedRadiusM = 3_000.0;
    private const double RailBedMaxBuriedShare = 0.001;
    private const double RailBedMaxWheelGapM = 0.25;

    // Showcase places first (France, England, station yard), then hilly country.
    private static readonly (string Name, double E, double N)[] RailBedPlaces =
    {
        ("france-train", 4_366, -6_222), ("england-train", -61_073, 225_598), ("station-yard", 1_797, -4_757),
    };

    private bool _railBedCheck;

    private void RunRailBedCheck()
    {
        var places = new List<(string Name, double E, double N)>(RailBedPlaces);
        if (ReadUserOption("--rail-bed-at") is { } custom)
        {
            places.Clear();
            foreach (string item in custom.Split(';'))
            {
                string[] en = item.Split(',');
                places.Add((item, double.Parse(en[0], CultureInfo.InvariantCulture),
                    double.Parse(en[1], CultureInfo.InvariantCulture)));
            }
        }

        bool pass = true;
        foreach ((string place, double e, double n) in places)
        foreach (bool roads in new[] { false, true })
        {
            string name = $"{place} {(roads ? "roads" : "rails")}";
            foreach (bool block in new[] { false, true })
            {
                var report = new RailBedReport();
                _structures.MeasureRailBed(e, n, RailBedRadiusM, block, _terrain.RenderedHeightAt, report, roads);
                if (report.Samples == 0)
                {
                    GD.Print($"[rail-bed] {name} {(block ? "block" : "cell")}: none");
                    continue;
                }

                var line = new System.Text.StringBuilder();
                for (int k = 0; k < RailBedReport.TerrainSteps.Length; k++)
                {
                    report.Depths[k].Sort();
                    double p99 = report.Depths[k][(int)(report.Depths[k].Count * 0.99)];
                    line.Append(FormattableString.Invariant(
                        $" step{RailBedReport.TerrainSteps[k]}={100.0 * report.Buried[k] / report.Samples:F2}%/p99={p99:F2}m"));
                }

                report.Clearances.Sort();
                double above(double share) => report.Clearances.Count == 0
                    ? 0.0
                    : report.Clearances[(int)((report.Clearances.Count - 1) * share)];
                (double gapP99, double gapMax, int wheels) = block || roads ? (0.0, 0.0, 0) : MeasureWheelGap(e, n, report);
                bool ok = report.Buried[0] <= report.Samples * RailBedMaxBuriedShare
                    && gapP99 <= RailBedMaxWheelGapM;
                pass &= ok;
                GD.Print(FormattableString.Invariant(
                    $"[rail-bed] {(ok ? "ok" : "BAD")} {name} {(block ? "block" : "cell")} cells={report.Cells} samples={report.Samples} vertices={report.RibbonVertices} bridgeTris={report.BridgeSamples} buried:{line} underWater={report.UnderWater}/{report.DeepestM:F2}m@{report.DeepestEast:F0},{report.DeepestNorth:F0} above: p50={above(0.5):F2}m p99={above(0.99):F2}m max={report.HighestM:F2}m@{report.HighestEast:F0},{report.HighestNorth:F0} build={report.BuildMs:F0}ms slowestLine={report.SlowestLineMs:F2}ms worst={report.WorstBuriedM:F2}m@{report.WorstEast:F0},{report.WorstNorth:F0} wheelGap p99={gapP99:F2}m max={gapMax:F2}m n={wheels}"));
            }
        }

        GD.Print($"[rail-bed] {(pass ? "PASS" : "FAIL")}");
        _quitAfterInit = true;
        GetTree().Quit(pass ? 0 : 1);
    }

    private (double P99, double Max, int Count) MeasureWheelGap(double east, double north, RailBedReport report)
    {
        var gaps = new List<double>();
        for (int i = 0; _railGraph is not null && i < _railGraph.EdgeCount; i++)
        {
            ref readonly RailEdge edge = ref _railGraph.GetEdge(i);
            if (edge.IsTunnel || edge.IsBridge)
            {
                continue;
            }

            for (double d = 0.0; d <= edge.LengthM; d += 10.0)
            {
                _railGraph.SampleEdge(i, d, out RailEdgeSample s);
                if (Math.Abs(s.EastM - east) > RailBedRadiusM || Math.Abs(s.NorthM - north) > RailBedRadiusM)
                {
                    continue;
                }

                if (NearestRail(report, s.EastM, s.NorthM) is { } rail)
                {
                    double wheel = _railGraph.SampleSmoothedElevation(i, d, _heightmap) + RailDamageVisual.RailheadHeightM;
                    gaps.Add(Math.Abs(wheel - rail));
                }
            }
        }

        if (gaps.Count == 0)
        {
            return (0.0, 0.0, 0);
        }

        gaps.Sort();
        return (gaps[(int)(gaps.Count * 0.99)], gaps[^1], gaps.Count);
    }

    private static double? NearestRail(RailBedReport report, double e, double n)
    {
        double best = 0.75 * 0.75;
        double? height = null;
        int cx = (int)Math.Floor(e / 4.0), cy = (int)Math.Floor(n / 4.0);
        for (int y = cy - 1; y <= cy + 1; y++)
        for (int x = cx - 1; x <= cx + 1; x++)
        {
            if (!report.Surface.TryGetValue((x, y), out var bucket))
            {
                continue;
            }

            foreach ((double pe, double pn, double py) in bucket)
            {
                double d = (pe - e) * (pe - e) + (pn - n) * (pn - n);
                if (d < best)
                {
                    (best, height) = (d, py);
                }
            }
        }

        return height;
    }
}
