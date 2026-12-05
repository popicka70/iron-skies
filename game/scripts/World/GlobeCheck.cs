using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Math;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal static class GlobeCheck
{
    private const double East0 = 691506.364, North0 = 5455241.9; // Europe meta.json

    private struct Stats
    {
        internal double Max;
        private double _sum;
        private int _count;

        internal void Add(double distance)
        {
            Max = Math.Max(Max, distance);
            _sum += distance;
            _count++;
        }

        internal readonly string Millimetres =>
            FormattableString.Invariant($"{Max * 1000:F3}/{_sum / _count * 1000:F3} (n={_count})");
    }

    internal static bool Run()
    {
        bool installed = true;
        GD.Print("[globe-check] max/mean mm, height=0, regular grid over source bounds");
        foreach (var (name, id, west, south, east, north) in new[]
        {
            ("Normandy", "normandy-1944", -24000, -24000, 24000, 24000),
            ("Italy north", "italy-north-1944", 568000, -536000, 1136000, -168000),
        })
        {
            foreach (int size in new[] { 1000, 2000, 8000, 16000, 64000, 400000, 4000000 })
                MeasureGrid(name, west, south, east, north, size);
            installed &= MeasureInstalledCells(id);
        }
        bool pass = Route() && installed;
        GD.Print($"[globe-check] {(pass ? "PASS" : "FAIL")}");
        return pass;
    }

    private static bool MeasureInstalledCells(string id)
    {
        string path = $"res://assets/terrain/{id}/structures/manifest.json";
        string json = FileAccess.GetFileAsString(path);
        if (string.IsNullOrEmpty(json))
        {
            GD.PushError($"[globe-check] Missing structures manifest: {path}");
            return false;
        }
        using JsonDocument manifest = JsonDocument.Parse(json);
        double size = manifest.RootElement.GetProperty("cellSizeMeters").GetDouble();
        double half = size / 2;
        var units = new Dictionary<(int X, int Y), Unit>();
        foreach (JsonElement cell in manifest.RootElement.GetProperty("cells").EnumerateArray())
        {
            int x = cell.GetProperty("x").GetInt32(), y = cell.GetProperty("y").GetInt32();
            units.Add((x, y), Anchor(East0 + x * size + half, North0 + y * size + half));
        }

        var edge = new Stats();
        var vertex = new Stats();
        foreach (var (key, unit) in units)
        {
            bool side = units.TryGetValue((key.X + 1, key.Y), out Unit east);
            bool top = units.TryGetValue((key.X, key.Y + 1), out Unit north);
            for (int i = -2; i <= 2; i++)
            {
                double t = i * half / 2;
                if (side) edge.Add((unit.Place(half, t, 0) - east.Place(-half, t, 0)).Length);
                if (top) edge.Add((unit.Place(t, half, 0) - north.Place(t, -half, 0)).Length);
            }
            for (int e = -1; e <= 1; e += 2)
            for (int n = -1; n <= 1; n += 2)
            {
                Vec3 exact = ToEcef(Unproject(East0 + key.X * size + half + e * half,
                    North0 + key.Y * size + half + n * half));
                vertex.Add((exact - unit.Place(e * half, n * half, 0)).Length);
            }
        }
        GD.Print($"[globe-check] {id} {units.Count} installed cells at height=0"
            + $" corner={vertex.Millimetres} shared-edge={edge.Millimetres}");
        return units.Count > 0;
    }

    internal static void MeasureTerrain(GlobeRender globe, double west, double south, int size,
        Func<double, double, double> meshHeight)
    {
        const int dimension = 3;
        const int step = 25;
        double half = size / 2.0;
        var vertices = new Stats();
        var seams = new Stats();
        for (int z = 0; z < dimension; z++)
        for (int x = 0; x < dimension; x++)
        {
            double east = west + x * size + half, north = south + z * size + half;
            Unit here = globe.UnitAt(east, north);
            Unit right = x + 1 < dimension ? globe.UnitAt(east + size, north) : default;
            Unit above = z + 1 < dimension ? globe.UnitAt(east, north + size) : default;
            for (double n = -half; n <= half; n += step)
            for (double e = -half; e <= half; e += step)
            {
                double h = meshHeight(east + e, north + n);
                Vec3 placed = here.Place(e, n, h);
                vertices.Add((placed - ToEcef(globe.GeodeticAt(east + e, north + n, h))).Length);
                if (e == half && x + 1 < dimension)
                    seams.Add((placed - right.Place(-half, n, h)).Length);
                if (n == half && z + 1 < dimension)
                    seams.Add((placed - above.Place(e, -half, h)).Length);
            }
        }
        GD.Print($"[globe-terrain-check] {dimension}x{dimension} at {size}m, {step}m vertices, "
            + $"source heights: max/mean mm vertex={vertices.Millimetres} seam={seams.Millimetres}");
    }

    private static void MeasureGrid(string name, double west, double south, double east, double north, int size)
    {
        var error = new Stats();
        var seams = new Stats();
        var boundary = new Stats();
        double half = size / 2.0;
        if (size == 4000000)
        {
            west = east = south = north = 0;
        }
        // At most 32 intervals per axis; include extrema even when stride does not divide the extent.
        double de = Math.Max(size, (east - west) / 32);
        double dn = Math.Max(size, (north - south) / 32);
        for (double n = south; ; n = Math.Min(north, n + dn))
        {
            for (double e = west; ; e = Math.Min(east, e + de))
            {
                double x = East0 + e, y = North0 + n;
                Unit a = Anchor(x, y);
                Unit b = size < 4000000 ? Anchor(x + size, y) : a;
                Unit c = size < 4000000 ? Anchor(x, y + size) : a;
                for (int i = -2; i <= 2; i++)
                {
                    double t = i * half / 2;
                    if (size < 4000000)
                    {
                        seams.Add((a.Place(half, t, 0) - b.Place(-half, t, 0)).Length);
                        seams.Add((a.Place(t, half, 0) - c.Place(t, -half, 0)).Length);
                    }
                    for (int j = -2; j <= 2; j++)
                    {
                        double s = j * half / 2;
                        double miss = (a.Place(t, s, 0) - ToEcef(Unproject(x + t, y + s))).Length;
                        error.Add(miss);
                        if (e == west || e == east || n == south || n == north)
                            boundary.Add(miss);
                    }
                }
                if (e == east) break;
            }
            if (n == north) break;
        }
        GD.Print($"[globe-check] {name} {size}m vertex={error.Millimetres}"
            + $" boundary={boundary.Millimetres} seam={(size < 4000000 ? seams.Millimetres : "n/a")}");
    }

    private static bool Route()
    {
        // Scripted great circle on geodetic latitude/longitude; sample WGS84
        // surface at each waypoint to measure distance rather than assuming R.
        var from = Geodetic.FromDegrees(49.223, -0.370);
        var to = Geodetic.FromDegrees(45.46, 9.19);
        Vec3 start = Tangent(from).Up, end = Tangent(to).Up;
        double angle = Math.Acos(start.Dot(end));
        const int steps = 4096;
        var origin = new RenderOrigin();
        var shifts = new Stats();
        Frame previous = default;
        Vec3 last = ToEcef(from);
        double distance = 0, initial = 0, final = 0, stepDrop = 0;
        int shiftCount = 0;
        for (int i = 0; i <= steps; i++)
        {
            double t = i / (double)steps;
            Vec3 v = (start * Math.Sin((1 - t) * angle) + end * Math.Sin(t * angle)) / Math.Sin(angle);
            var p = new Geodetic(Math.Asin(v.Z), Math.Atan2(v.Y, v.X), 0);
            Vec3 point = ToEcef(p);
            Utm grid = Project(p);
            if (i > 0)
            {
                distance += (point - last).Length;
                Vec3 heading = Tangent(p).ToLocalVector(point - last);
                final = Math.Atan2(heading.X, heading.Y) / Degrees;
                if (i == 1)
                {
                    Vec3 departure = Tangent(from).ToLocalVector(point - last);
                    initial = Math.Atan2(departure.X, departure.Y) / Degrees;
                }
            }
            bool changed = origin.Update(grid.East - East0, grid.North - North0);
            if (changed || i == 0)
            {
                Frame current = Anchor(East0 + origin.East, North0 + origin.North).Basis;
                if (i > 0)
                {
                    Vec3 before = previous.ToEcef(SimBridge.ToSim(SimBridge.ToGodot(previous.ToLocal(point))));
                    Vec3 after = current.ToEcef(SimBridge.ToSim(SimBridge.ToGodot(current.ToLocal(point))));
                    shifts.Add((before - after).Length);
                    shiftCount++;
                }
                previous = current;
            }
            Frame local = Tangent(p);
            Vec3 oneTick = local.ToEcef(new(120.0 / 240, 0, 0));
            stepDrop = Math.Max(stepDrop, Math.Abs(FromEcef(oneTick).Height));
            last = point;
        }
        // Independent PROJ geod +ellps=WGS84 -I (see spec 0021).
        const double geodesic = 833937.557;
        GD.Print(string.Create(CultureInfo.InvariantCulture,
            $"[globe-check] route surface={distance:F3}m vs geod={distance - geodesic:+0.000;-0.000;0.000}m initial={initial:F5}deg final={final:F5}deg cellShifts={shiftCount} jump={shifts.Millimetres}mm oneTickTangentOffsetAt120mps={stepDrop * 1e9:F1}nm"));
        return shifts.Max < RenderOrigin.PrecisionBudgetMeters && shiftCount > 0
            && Math.Abs(distance - geodesic) < 0.1 && (last - ToEcef(to)).Length < 1e-5;
    }
}
