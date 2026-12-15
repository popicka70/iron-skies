using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;
using IOFile = System.IO.File;

namespace IronSkies.Game.World;

/// <summary>
/// Top-down sun-neutral orthographic calibration capture (Spec 0050 / ADR-0026).
/// Invoked only when <c>--ortho-capture &lt;plan.json&gt;</c> is passed to <c>Main.tscn</c>.
/// </summary>
internal static class OrthoCapture
{
    private sealed class Plan
    {
        [JsonPropertyName("output_dir")] public string OutputDir { get; set; } = ".";
        [JsonPropertyName("shots")] public List<Shot> Shots { get; set; } = new();
    }

    private sealed class Shot
    {
        [JsonPropertyName("name")] public string Name { get; set; } = "ortho";
        [JsonPropertyName("center_east")] public double CenterEast { get; set; }
        [JsonPropertyName("center_north")] public double CenterNorth { get; set; }
        [JsonPropertyName("span_meters")] public double SpanMeters { get; set; } = 4000.0;
        [JsonPropertyName("pixel_size")] public int PixelSize { get; set; } = 1024;
        [JsonPropertyName("settle_frames")] public int SettleFrames { get; set; } = 90;
        [JsonPropertyName("sun_neutral")] public bool SunNeutral { get; set; } = true;
    }

    public static async void Run(
        Node host,
        string planPath,
        RenderOrigin renderOrigin,
        Camera3D camera,
        Godot.Environment? environment,
        DirectionalLight3D? sun,
        Action<double, double> onRebase,
        Action<double, double, double> onFocus)
    {
        int exitCode = 1;
        try
        {
            exitCode = await RunAsync(
                host, planPath, renderOrigin, camera, environment, sun, onRebase, onFocus);
        }
        catch (Exception ex)
        {
            GD.PushError($"[ortho-capture] failed: {ex}");
        }
        finally
        {
            host.GetTree().Quit(exitCode);
        }
    }

    private static async Task<int> RunAsync(
        Node host,
        string planPath,
        RenderOrigin renderOrigin,
        Camera3D camera,
        Godot.Environment? environment,
        DirectionalLight3D? sun,
        Action<double, double> onRebase,
        Action<double, double, double> onFocus)
    {
        string rawJson = await IOFile.ReadAllTextAsync(planPath);
        Plan plan = JsonSerializer.Deserialize<Plan>(rawJson)
            ?? throw new InvalidDataException($"Invalid ortho capture plan: {planPath}");
        string outDir = Path.IsPathRooted(plan.OutputDir)
            ? Path.GetFullPath(plan.OutputDir)
            : Path.GetFullPath(Path.Combine(ProjectSettings.GlobalizePath("res://.."), plan.OutputDir));
        Directory.CreateDirectory(outDir);

        GD.Print($"[ortho-capture] plan={planPath} shots={plan.Shots.Count} out={outDir}");

        Viewport viewport = host.GetViewport();
        bool origFog = environment?.FogEnabled ?? false;
        bool origVolFog = environment?.VolumetricFogEnabled ?? false;
        float origAmbEnergy = environment?.AmbientLightEnergy ?? 0.35f;
        float origAmbSky = environment?.AmbientLightSkyContribution ?? 0.5f;
        bool origSunShadow = sun?.ShadowEnabled ?? true;
        float origSunEnergy = sun?.LightEnergy ?? 1.0f;
        Transform3D origSunXform = sun?.GlobalTransform ?? Transform3D.Identity;

        try
        {
            for (int i = 0; i < plan.Shots.Count; i++)
            {
                Shot shot = plan.Shots[i];
                onRebase(shot.CenterEast, shot.CenterNorth);
                double focusAlt = Math.Max(shot.SpanMeters, 2500.0);
                onFocus(shot.CenterEast, shot.CenterNorth, focusAlt);

                ApplyLighting(shot.SunNeutral, environment, sun,
                    origFog, origVolFog, origAmbEnergy, origAmbSky,
                    origSunShadow, origSunEnergy, origSunXform);

                PlaceOrthoCamera(camera, renderOrigin, shot);
                await WaitFrames(host, Math.Max(12, shot.SettleFrames));
                // Re-place camera in case rebase/origin shifted slightly during settle.
                PlaceOrthoCamera(camera, renderOrigin, shot);
                await WaitFrames(host, 6);

                using Image frame = viewport.GetTexture().GetImage();
                int side = Math.Min(frame.GetWidth(), frame.GetHeight());
                int cropX = Math.Max(0, (frame.GetWidth() - side) / 2);
                int cropY = Math.Max(0, (frame.GetHeight() - side) / 2);
                using Image square = frame.GetRegion(new Rect2I(cropX, cropY, side, side));
                int px = Math.Clamp(shot.PixelSize, 64, 4096);
                if (square.GetWidth() != px || square.GetHeight() != px)
                {
                    square.Resize(px, px, Image.Interpolation.Lanczos);
                }
                string filePath = Path.Combine(outDir, $"{shot.Name}.png");
                square.SavePng(filePath);
                GD.Print($"[ortho-capture] wrote {filePath} ({px}x{px}, span={shot.SpanMeters:F0}m)");
            }
        }
        finally
        {
            if (environment is not null)
            {
                environment.FogEnabled = origFog;
                environment.VolumetricFogEnabled = origVolFog;
                environment.AmbientLightEnergy = origAmbEnergy;
                environment.AmbientLightSkyContribution = origAmbSky;
            }
            if (sun is not null)
            {
                sun.ShadowEnabled = origSunShadow;
                sun.LightEnergy = origSunEnergy;
                sun.GlobalTransform = origSunXform;
            }
        }

        return 0;
    }

    private static void ApplyLighting(
        bool sunNeutral,
        Godot.Environment? environment,
        DirectionalLight3D? sun,
        bool origFog,
        bool origVolFog,
        float origAmbEnergy,
        float origAmbSky,
        bool origSunShadow,
        float origSunEnergy,
        Transform3D origSunXform)
    {
        if (environment is not null)
        {
            environment.FogEnabled = !sunNeutral && origFog;
            environment.VolumetricFogEnabled = !sunNeutral && origVolFog;
            environment.AmbientLightEnergy = sunNeutral ? 0.95f : origAmbEnergy;
            environment.AmbientLightSkyContribution = sunNeutral ? 0.72f : origAmbSky;
        }
        if (sun is not null)
        {
            sun.ShadowEnabled = !sunNeutral && origSunShadow;
            sun.LightEnergy = sunNeutral ? 0.65f : origSunEnergy;
            sun.GlobalTransform = sunNeutral
                ? new Transform3D(Basis.LookingAt(Vector3.Down, Vector3.Forward), Vector3.Zero)
                : origSunXform;
        }
    }

    private static void PlaceOrthoCamera(Camera3D camera, RenderOrigin origin, Shot shot)
    {
        camera.Projection = Camera3D.ProjectionType.Orthogonal;
        camera.Size = (float)Math.Max(64.0, shot.SpanMeters);
        camera.Near = 25.0f;
        camera.Far = 25000.0f;
        Vector3 pos = SimBridge.ToGodot(new Vec3(shot.CenterEast, shot.CenterNorth, 6500.0), origin);
        Vector3 target = SimBridge.ToGodot(new Vec3(shot.CenterEast, shot.CenterNorth, 0.0), origin);
        Vector3 up = origin.Globe is { } globe
            ? globe.EcefVector(globe.SurfaceAt(shot.CenterEast, shot.CenterNorth).North).Normalized()
            : Vector3.Forward;
        camera.GlobalPosition = pos;
        camera.LookAt(target, up);
    }

    private static async Task WaitFrames(Node host, int count)
    {
        for (int i = 0; i < count; i++)
        {
            await host.ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        }
    }
}
