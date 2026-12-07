using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text.Json;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Scripted capture and mesh-accuracy probe for <c>tools/check_terrain_lod.py</c>.
/// Invoked only when <c>--terrain-lod-capture &lt;plan.json&gt;</c> is passed to <c>Main.tscn</c>.
/// Works identically in flat and <c>--globe</c> modes without modifying gameplay or physics.
/// </summary>
internal static class TerrainLodCapture
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        WriteIndented = true,
    };

    private sealed class Plan
    {
        public string OutputDir { get; set; } = "";
        public List<ShotSpec> Shots { get; set; } = new();
        public List<ProbeSpec> Probes { get; set; } = new();
    }

    private sealed class ShotSpec
    {
        public string Name { get; set; } = "";
        public double CamEast { get; set; }
        public double CamNorth { get; set; }
        public double CamAlt { get; set; }
        public double TargetEast { get; set; }
        public double TargetNorth { get; set; }
        public double TargetAlt { get; set; }
        public float Fov { get; set; } = 50.0f;
        public double FocusEast { get; set; }
        public double FocusNorth { get; set; }
        public bool RebuildFar { get; set; } = true;
        public bool LodMask { get; set; } = true;
        public int LodDebug { get; set; } = 0;
        public double? OuterViewMeters { get; set; }
    }

    private sealed class ProbeSpec
    {
        public string Name { get; set; } = "";
        public double FocusEast { get; set; }
        public double FocusNorth { get; set; }
        public double PeakEast { get; set; }
        public double PeakNorth { get; set; }
        public double BoxHalfMeters { get; set; } = 2_000.0;
        public double GridStepMeters { get; set; } = 200.0;
        public double? OuterViewMeters { get; set; }
    }

    internal static async void Run(
        Node host,
        string planPath,
        TerrainWorld terrain,
        ITerrainSource heightmap,
        RenderOrigin renderOrigin,
        Node3D worldRoot,
        Camera3D camera,
        Action<double, double> rebaseAction)
    {
        try
        {
            await RunAsync(host, planPath, terrain, heightmap, renderOrigin, worldRoot, camera, rebaseAction);
            host.GetTree().Quit(0);
        }
        catch (Exception ex)
        {
            GD.PushError($"[terrain-lod-capture] failed: {ex}");
            host.GetTree().Quit(1);
        }
    }

    private static async Task RunAsync(
        Node host,
        string planPath,
        TerrainWorld terrain,
        ITerrainSource heightmap,
        RenderOrigin renderOrigin,
        Node3D worldRoot,
        Camera3D camera,
        Action<double, double> rebaseAction)
    {
        string text = File.ReadAllText(planPath);
        Plan plan = JsonSerializer.Deserialize<Plan>(text, JsonOptions)
            ?? throw new InvalidDataException($"Invalid capture plan: {planPath}");
        string outDir = string.IsNullOrWhiteSpace(plan.OutputDir)
            ? Path.GetDirectoryName(Path.GetFullPath(planPath)) ?? "."
            : plan.OutputDir;
        Directory.CreateDirectory(outDir);

        GD.Print($"[terrain-lod-capture] plan={planPath} shots={plan.Shots.Count} probes={plan.Probes.Count} globe={renderOrigin.Globe is not null}");

        foreach (ShotSpec shot in plan.Shots)
        {
            if (shot.OuterViewMeters is { } outer)
                terrain.SetViewRange(outer);

            rebaseAction(shot.CamEast, shot.CamNorth);
            terrain.RefreshAndPrewarm(
                new Vector3((float)shot.FocusEast, 0.0f, (float)-shot.FocusNorth),
                rebuildFar: shot.RebuildFar);

            PlaceCamera(camera, renderOrigin,
                shot.CamEast, shot.CamNorth, shot.CamAlt,
                shot.TargetEast, shot.TargetNorth, shot.TargetAlt,
                shot.Fov);

            terrain.SetLodDebugOverride(shot.LodDebug);
            await WaitFrames(host, 3);
            Image normalImg = host.GetViewport().GetTexture().GetImage();
            string pngPath = Path.Combine(outDir, $"{shot.Name}.png");
            Error err = normalImg.SavePng(pngPath);
            if (err != Error.Ok)
                throw new IOException($"Failed to save {pngPath}: {err}");
            if (shot.LodDebug != 0)
                terrain.SetLodDebugOverride(0);

            if (shot.LodMask)
            {
                terrain.SetLodDebugOverride(1);
                await WaitFrames(host, 2);
                Image lodImg = host.GetViewport().GetTexture().GetImage();
                string lodPath = Path.Combine(outDir, $"{shot.Name}-lod.png");
                Error lodErr = lodImg.SavePng(lodPath);
                if (lodErr != Error.Ok)
                    throw new IOException($"Failed to save {lodPath}: {lodErr}");
                terrain.SetLodDebugOverride(0);
            }

            GD.Print($"[terrain-lod-capture] shot={shot.Name} cam=({shot.CamEast:F0},{shot.CamNorth:F0},{shot.CamAlt:F0}) focus=({shot.FocusEast:F0},{shot.FocusNorth:F0}) rebuildFar={shot.RebuildFar}");
        }

        if (plan.Probes.Count > 0)
        {
            var results = new List<Dictionary<string, object>>();
            foreach (ProbeSpec probe in plan.Probes)
            {
                if (probe.OuterViewMeters is { } outer)
                    terrain.SetViewRange(outer);
                rebaseAction(probe.FocusEast, probe.FocusNorth);
                terrain.RefreshAndPrewarm(
                    new Vector3((float)probe.FocusEast, 0.0f, (float)-probe.FocusNorth),
                    rebuildFar: true);
                results.Add(MeasureProbe(terrain, heightmap, probe));
            }

            string probeOut = Path.Combine(outDir, "mesh_errors.json");
            File.WriteAllText(probeOut, JsonSerializer.Serialize(results, JsonOptions));
            GD.Print($"[terrain-lod-capture] wrote {probeOut}");
        }
    }

    private static Dictionary<string, object> MeasureProbe(
        TerrainWorld terrain, ITerrainSource heightmap, ProbeSpec probe)
    {
        double step = Math.Max(25.0, probe.GridStepMeters);
        double half = Math.Max(step, probe.BoxHalfMeters);
        int count = (int)Math.Round(2.0 * half / step) + 1;

        var trueHeights = new List<double>(count * count);
        var meshHeights = new List<double>(count * count);
        var trueNormals = new List<Vector3>(count * count);
        var meshNormals = new List<Vector3>(count * count);
        var sources = new Dictionary<string, int>();

        double minTrue = double.PositiveInfinity;
        double maxTrue = double.NegativeInfinity;
        double maxMesh = double.NegativeInfinity;

        for (int j = 0; j < count; j++)
        {
            double north = probe.PeakNorth - half + j * step;
            for (int i = 0; i < count; i++)
            {
                double east = probe.PeakEast - half + i * step;
                if (!terrain.SampleRenderedSurface(east, north, out double mh, out Vector3 mn, out string src))
                    continue;

                double th = TrueDemHeight(terrain, heightmap, east, north);
                Vector3 tn = TrueDemNormal(terrain, heightmap, east, north);

                trueHeights.Add(th);
                meshHeights.Add(mh);
                trueNormals.Add(tn);
                meshNormals.Add(mn);
                sources[src] = sources.TryGetValue(src, out int c) ? c + 1 : 1;

                if (th < minTrue) minTrue = th;
                if (th > maxTrue) maxTrue = th;
                if (mh > maxMesh) maxMesh = mh;
            }
        }

        double ridgeThreshold = minTrue + 0.70 * Math.Max(1.0, maxTrue - minTrue);
        var allAbsErr = new List<double>();
        var ridgeErr = new List<double>();
        var ridgeAbsErr = new List<double>();
        var ridgeNormalDeg = new List<double>();
        double sqAll = 0.0, sqRidge = 0.0;

        for (int k = 0; k < trueHeights.Count; k++)
        {
            double err = meshHeights[k] - trueHeights[k];
            double absErr = Math.Abs(err);
            allAbsErr.Add(absErr);
            sqAll += err * err;

            if (trueHeights[k] >= ridgeThreshold)
            {
                ridgeErr.Add(err);
                ridgeAbsErr.Add(absErr);
                sqRidge += err * err;
                float dot = Math.Clamp(trueNormals[k].Normalized().Dot(meshNormals[k].Normalized()), -1.0f, 1.0f);
                ridgeNormalDeg.Add(Math.Acos(dot) * 180.0 / Math.PI);
            }
        }

        allAbsErr.Sort();
        ridgeAbsErr.Sort();
        ridgeNormalDeg.Sort();

        double dpe = probe.PeakEast - probe.FocusEast;
        double dpn = probe.PeakNorth - probe.FocusNorth;
        double distM = Math.Sqrt(dpe * dpe + dpn * dpn);
        var entry = new Dictionary<string, object>
        {
            ["name"] = probe.Name,
            ["distance_m"] = Math.Round(distM, 1),
            ["samples"] = trueHeights.Count,
            ["sources"] = sources,
            ["true_peak_m"] = Math.Round(maxTrue, 2),
            ["mesh_peak_m"] = Math.Round(maxMesh, 2),
            ["peak_error_m"] = Math.Round(maxMesh - maxTrue, 2),
            ["all_rms_m"] = trueHeights.Count > 0 ? Math.Round(Math.Sqrt(sqAll / trueHeights.Count), 2) : 0.0,
            ["all_p95_abs_m"] = Math.Round(Percentile(allAbsErr, 0.95), 2),
            ["ridge_samples"] = ridgeErr.Count,
            ["ridge_mean_signed_m"] = ridgeErr.Count > 0 ? Math.Round(Mean(ridgeErr), 2) : 0.0,
            ["ridge_rms_m"] = ridgeErr.Count > 0 ? Math.Round(Math.Sqrt(sqRidge / ridgeErr.Count), 2) : 0.0,
            ["ridge_p95_abs_m"] = Math.Round(Percentile(ridgeAbsErr, 0.95), 2),
            ["ridge_max_abs_m"] = ridgeAbsErr.Count > 0 ? Math.Round(ridgeAbsErr[^1], 2) : 0.0,
            ["normal_p50_deg"] = Math.Round(Percentile(ridgeNormalDeg, 0.50), 2),
            ["normal_p95_deg"] = Math.Round(Percentile(ridgeNormalDeg, 0.95), 2),
        };

        GD.Print(string.Format(CultureInfo.InvariantCulture,
            "[terrain-lod-probe] {0} d={1:F0}m truePeak={2:F1}m meshPeak={3:F1}m peakErr={4:+0.0;-0.0}m ridgeRMS={5:F1}m normP95={6:F1}deg",
            probe.Name, distM, maxTrue, maxMesh, maxMesh - maxTrue,
            entry["ridge_rms_m"], entry["normal_p95_deg"]));
        return entry;
    }

    private static double TrueDemHeight(TerrainWorld terrain, ITerrainSource heightmap, double east, double north)
    {
        if (terrain.GeographicTerrain is { } geo)
            return geo.HeightAt(east, north, GeodeticTerrain.Fine);
        return heightmap.HeightAt(east, north);
    }

    private static Vector3 TrueDemNormal(TerrainWorld terrain, ITerrainSource heightmap, double east, double north)
    {
        const double s = 25.0;
        double w = TrueDemHeight(terrain, heightmap, east - s, north);
        double e = TrueDemHeight(terrain, heightmap, east + s, north);
        double so = TrueDemHeight(terrain, heightmap, east, north - s);
        double no = TrueDemHeight(terrain, heightmap, east, north + s);
        return new Vector3((float)(-(e - w) / (2.0 * s)), 1.0f, (float)((no - so) / (2.0 * s))).Normalized();
    }

    private static void PlaceCamera(
        Camera3D camera, RenderOrigin origin,
        double camEast, double camNorth, double camAlt,
        double targetEast, double targetNorth, double targetAlt,
        float fov)
    {
        camera.Near = 1.0f;
        camera.Fov = fov;
        Vector3 pos = SimBridge.ToGodot(new Vec3(camEast, camNorth, camAlt), origin);
        Vector3 target = SimBridge.ToGodot(new Vec3(targetEast, targetNorth, targetAlt), origin);
        Vector3 up = origin.Globe is { } globe
            ? globe.EcefVector(globe.SurfaceAt(camEast, camNorth).Up).Normalized()
            : Vector3.Up;
        camera.GlobalPosition = pos;
        camera.LookAt(target, up);
    }

    private static async Task WaitFrames(Node host, int count)
    {
        for (int i = 0; i < count; i++)
            await host.ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
    }

    private static double Mean(List<double> values)
    {
        double sum = 0.0;
        for (int i = 0; i < values.Count; i++) sum += values[i];
        return values.Count > 0 ? sum / values.Count : 0.0;
    }

    private static double Percentile(List<double> sorted, double p)
    {
        if (sorted.Count == 0) return 0.0;
        double idx = Math.Clamp(p, 0.0, 1.0) * (sorted.Count - 1);
        int lo = (int)Math.Floor(idx);
        int hi = Math.Min(lo + 1, sorted.Count - 1);
        return sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo);
    }
}
