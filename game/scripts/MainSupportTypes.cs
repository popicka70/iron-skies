using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Runtime;
using System.Text;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Mission;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

internal sealed class CountingObstacleField : IObstacleField
{
    private readonly IObstacleField _inner;

    public CountingObstacleField(IObstacleField inner)
    {
        _inner = inner;
    }

    public int Queries { get; private set; }
    public int Hits { get; private set; }

    public void Reset()
    {
        Queries = 0;
        Hits = 0;
    }

    public bool Intersects(Vec3 point)
    {
        Queries++;
        bool hit = _inner.Intersects(point);
        Hits += hit ? 1 : 0;
        return hit;
    }

    public bool SegmentHits(Vec3 from, Vec3 to, out double t)
    {
        Queries++;
        bool hit = _inner.SegmentHits(from, to, out t);
        Hits += hit ? 1 : 0;
        return hit;
    }
}

/// <summary>
/// Stream-stall diagnostic: runs last each frame (process_priority 1000) and logs
/// the true main-thread time (Main + every streamer _Process) next to the frame
/// delta, so a 33 ms frame with a small main-thread time is provably render-bound.
/// Only active with --perf-trace.
/// </summary>
internal sealed partial class FrameTimer : Node
{
    public override void _Ready() => SetProcess(PerfTrace.Enabled);

    public override void _Process(double delta)
    {
        if (!PerfTrace.Enabled)
            return;
        double frameMs = delta * 1000.0;
        if (frameMs < 16.7)
            return;
        // Render-stall: on a slow frame, log the render-side monitors so the stall
        // can be tied to a change (texture/VRAM upload, draw-call or primitive spike)
        // rather than guessed. The main-thread time alone does not explain a 33 ms
        // frame; these show what the GPU/renderer was doing.
        double videoMemMb = Performance.GetMonitor(
            Performance.Monitor.RenderVideoMemUsed) / (1024.0 * 1024.0);
        double textureMemMb = Performance.GetMonitor(
            Performance.Monitor.RenderTextureMemUsed) / (1024.0 * 1024.0);
        int drawCalls = (int)Performance.GetMonitor(
            Performance.Monitor.RenderTotalDrawCallsInFrame);
        int primitives = (int)Performance.GetMonitor(
            Performance.Monitor.RenderTotalPrimitivesInFrame);
        double processMs = Performance.GetMonitor(
            Performance.Monitor.TimeProcess) * 1000.0;
        GD.Print($"[frame] t={PerfTrace.TotalSeconds:F1}s main={PerfTrace.FrameElapsedMs:F2} ms frame={frameMs:F2} ms"
            + $" processMs={processMs:F2} vram={videoMemMb:F0} tex={textureMemMb:F0} draws={drawCalls} prims={primitives}");
    }
}

internal sealed class ConstantGroundSurface(double heightM) : IGroundSurface
{
    public double HeightAt(double eastMeters, double northMeters) => heightM;
}


/// <summary>
/// A supply truck at a strike target. The body/canvas materials and the smoke emitter
/// let the wreck read (darkened, tilted, burning) once the sim target is destroyed.
/// </summary>
internal sealed class StrikeTruck
{
    public required Node3D Node;
    public required Vec3 Position;
    public required DamageTarget Target;
    public required StandardMaterial3D Body;
    public required StandardMaterial3D Canvas;
    public DamageSmoke? Smoke;
    public MeshInstance3D? Fire;
    public bool Wrecked;
    public float Yaw;

    /// <summary>
    /// A procedural 1944 supply truck (Opel Blitz class, 6.0 x 2.3 x 2.7 m): chassis,
    /// front cab with windscreen and roof, canvas-covered cargo bed and six wheels, in
    /// military olive with a lighter cab and a dark canvas (so it reads at ~150 m). No new
    /// art files (spec 0011 S5b rework goal 2). The local origin is the ground contact
    /// point; the caller sets the world position.
    /// </summary>
    internal static StrikeTruck Build(DamageTarget target, Vec3 position, float yaw)
    {
        var body = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.34f, 0.37f, 0.26f),
            Roughness = 0.85f,
            Metallic = 0.05f,
        };
        var cab = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.40f, 0.42f, 0.31f),
            Roughness = 0.80f,
            Metallic = 0.05f,
        };
        var canvas = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.20f, 0.21f, 0.17f),
            Roughness = 0.95f,
        };
        var glass = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.10f, 0.12f, 0.12f),
            Roughness = 0.25f,
            Metallic = 0.30f,
        };
        var tyre = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.06f, 0.06f, 0.06f),
            Roughness = 0.95f,
        };

        var root = new Node3D
        {
            Name = "SupplyTruck",
            RotationDegrees = new Vector3(0.0f, yaw, 0.0f),
        };

        // Chassis rail (length along Z, 5.8 m) and front bumper.
        AddBox(root, body, new Vector3(2.2f, 0.35f, 5.8f), new Vector3(0.0f, 0.55f, 0.0f));
        AddBox(root, body, new Vector3(2.35f, 0.25f, 0.25f), new Vector3(0.0f, 0.60f, -3.05f));
        // Front cab (z -3.0..-1.2), 2.2 wide, up to 2.7 m; roof and windscreen.
        AddBox(root, cab, new Vector3(2.2f, 1.7f, 1.8f), new Vector3(0.0f, 1.45f, -2.1f));
        AddBox(root, cab, new Vector3(2.25f, 0.16f, 1.85f), new Vector3(0.0f, 2.38f, -2.1f));
        AddBox(root, glass, new Vector3(1.95f, 0.55f, 0.06f), new Vector3(0.0f, 1.85f, -3.01f));
        AddBox(root, glass, new Vector3(0.06f, 0.50f, 1.20f), new Vector3(-1.11f, 1.85f, -2.1f));
        AddBox(root, glass, new Vector3(0.06f, 0.50f, 1.20f), new Vector3(1.11f, 1.85f, -2.1f));
        // Rear cargo bed (z -1.0..3.0) with a dark canvas tilt over the load.
        AddBox(root, body, new Vector3(2.3f, 1.0f, 4.0f), new Vector3(0.0f, 1.20f, 1.0f));
        AddBox(root, canvas, new Vector3(2.28f, 1.05f, 3.6f), new Vector3(0.0f, 2.05f, 0.9f));
        AddBox(root, canvas, new Vector3(2.20f, 0.18f, 3.7f), new Vector3(0.0f, 2.62f, 0.9f));

        // Six wheels (radius 0.5, width 0.3), axles along X.
        float[] axles = { -2.1f, 1.1f, 2.2f };
        for (int a = 0; a < axles.Length; a++)
        {
            for (int s = -1; s <= 1; s += 2)
            {
                var wheel = new MeshInstance3D
                {
                    Mesh = new CylinderMesh
                    {
                        TopRadius = 0.5f, BottomRadius = 0.5f, Height = 0.3f,
                        RadialSegments = 12,
                    },
                    MaterialOverride = tyre,
                };
                wheel.RotationDegrees = new Vector3(0.0f, 0.0f, 90.0f);
                wheel.Position = new Vector3(s * 1.08f, 0.5f, axles[a]);
                root.AddChild(wheel);
            }
        }

        DamageSmoke smoke = new();
        root.AddChild(smoke);
        smoke.Build();
        smoke.Position = new Vector3(0.0f, 2.3f, -1.4f);
        smoke.Visible = false;

        // Turbulent licking flame tongues over the cargo bed so a wreck reads as burning
        // cleanly at both close-up and ~150 m without any circular glow blob.
        var truckFireMat = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/structure_fire.gdshader"),
            RenderPriority = 3,
        };
        float truckSeed = MathF.Abs((float)Math.Sin(position.X * 0.13 + position.Y * 0.07));
        truckFireMat.SetShaderParameter("fallback_custom", new Vector4(0.0f, 1.50f, truckSeed, 0.95f));
        var fire = new MeshInstance3D
        {
            Mesh = new QuadMesh
            {
                Size = new Vector2(3.8f, 5.6f),
                Material = truckFireMat,
            },
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Position = new Vector3(0.0f, 3.6f, 0.8f),
            Visible = false,
        };
        root.AddChild(fire);

        return new StrikeTruck
        {
            Node = root,
            Position = position,
            Target = target,
            Body = body,
            Canvas = canvas,
            Smoke = smoke,
            Fire = fire,
            Yaw = yaw,
        };
    }

    private static void AddBox(Node3D root, Material material, Vector3 size, Vector3 pos)
    {
        var box = new MeshInstance3D
        {
            Mesh = new BoxMesh { Size = size },
            MaterialOverride = material,
        };
        box.Position = pos;
        root.AddChild(box);
    }
}
