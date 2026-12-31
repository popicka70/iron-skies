using System;
using System.Collections.Generic;
using Godot;
using IronSkies.Game.World;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game;

/// <summary>
/// Client-side combat presentation: tracer lines from the authoritative projectile list
/// and simple target boxes whose colour reflects health. Nothing here affects hit
/// resolution; the simulation owns that.
/// </summary>
public sealed partial class CombatVisual : Node3D
{
    internal GlobeRender? Globe { get; set; }
    internal RenderOrigin? RenderOrigin { get; set; }

    /// <summary>
    /// Spec 0038 L1: render time minus the latest physics tick's time (seconds). Projectiles
    /// are drawn at <c>position + velocity · offset</c> and <c>age + offset</c>, so tracers
    /// line up with aircraft drawn at render time; rounds not yet fired at render time are
    /// skipped. 0 (the default, <c>--pose-mode latest</c>) draws the latest tick.
    /// </summary>
    internal double RenderTimeOffsetSeconds { get; set; }
    private long _lastOriginEpoch = -1;
    private readonly List<NetGlobeEntity> _netEntities = new(64);
    private double _netAge;
    private MultiMesh? _netStores;
    private byte _netLocalPlayer;

    internal void SetNetEntities(IReadOnlyList<NetGlobeEntity> entities, byte localPlayer)
    {
        _netEntities.Clear();
        for (int i = 0; i < entities.Count; i++)
        {
            _netEntities.Add(entities[i]);
        }
        _netLocalPlayer = localPlayer;
        _netAge = 0;
    }

    private Vector3 CombatPosition(Vec3 position) =>
        Globe?.EcefPosition(position)
        ?? (RenderOrigin is not null
            ? SimBridge.ToGodot(position, RenderOrigin)
            : SimBridge.ToGodot(position));

    private void EnsureRenderSpaceTransform()
    {
        if (Globe is not null || RenderOrigin is not null)
        {
            TopLevel = true;
            if (IsInsideTree())
            {
                GlobalTransform = Transform3D.Identity;
            }
        }
    }

    public override void _Ready()
    {
        EnsureRenderSpaceTransform();
    }

    private sealed class TargetVisual
    {
        public required DamageTarget Target { get; init; }
        public required MeshInstance3D Node { get; init; }
        public required StandardMaterial3D Material { get; init; }
    }

    private readonly List<TargetVisual> _targets = new();

    private readonly List<AircraftSimulator> _sims = new();

    /// <summary>
    /// Defensive-gun mounts (spec 0011 S2b): their projectiles are drawn with the same
    /// calibrated tracer pipeline as fixed guns (Spec 0093 Step 2).
    /// </summary>
    private readonly List<GunnerSystem> _gunners = new();

    private static readonly StringName NightBoostParam = "night_boost";
    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";
    private static readonly StringName NightFactorParam = "night_factor";

    // Pooled ballistic impact state & methods live in CombatVisual.Impacts.cs.

    /// <summary>
    /// Tracer streaks are drawn as pooled <see cref="MultiMesh"/> batches (one draw call
    /// per active shader): transforms and custom data are rewritten in place and
    /// <see cref="MultiMesh.VisibleInstanceCount"/> limits the drawn instances (zero
    /// per-frame heap allocations).
    /// </summary>
    private MultiMesh _tracers = null!;
    private MultiMeshInstance3D _tracersNode = null!;
    private ShaderMaterial? _tracersMat;
    private MultiMesh? _spitfireTracers;
    private MultiMeshInstance3D? _spitfireTracersNode;
    private ShaderMaterial? _spitfireTracersMat;
    private MultiMesh? _calibratedTracers;
    private MultiMeshInstance3D? _calibratedTracersNode;
    private ShaderMaterial? _calibratedTracersMat;
    private MultiMesh? _tracerSmoke;
    private MultiMeshInstance3D? _tracerSmokeNode;
    private ShaderMaterial? _tracerSmokeMat;
    private float _lastNightBoost = 1.0f;
    private int _tracerCount;

    /// <summary>Tracers drawn on the last frame (the <c>[perf]</c> log).</summary>
    public int TracerCount => _tracerCount;

    /// <summary>Pool capacity (instances); the visible count is set per frame.</summary>
    private const int MaxTracers = 4096;

    /// <summary>Tracer streak thickness (m) — tapered glow core + amber halo visible at 250-900 m gunner range.</summary>
    private const float TracerThickness = 0.40f;

    /// <summary>
     /// Draw a tracer for every Nth round (period belt practice: USAAF .50 belts were
     /// typically 1 tracer in 5, RAF .303 1 in 4-5; German MG 131 per belt). The rounds of
     /// one burst share the id counter, so this is every Nth round of the stream.
     /// </summary>
    private const int TracerEveryNth = 5;

    public void Build()
    {
        ArrayMesh tracerMesh = BuildCrossedTracerMesh();
        Shader? tracerShader = ResourceLoader.Load<Shader>("res://assets/shaders/combat_tracer.gdshader");
        Material tracerMaterial;
        bool useCustomData;
        Mesh mesh;
        if (tracerShader is not null)
        {
            _tracersMat = new ShaderMaterial
            {
                Shader = tracerShader,
                RenderPriority = 2,
            };
            tracerMaterial = _tracersMat;
            mesh = tracerMesh;
            useCustomData = true;
        }
        else
        {
            mesh = new BoxMesh { Size = Vector3.One };
            tracerMaterial = new StandardMaterial3D
            {
                AlbedoColor = new Color(1.0f, 0.62f, 0.18f),
                EmissionEnabled = true,
                Emission = new Color(1.0f, 0.55f, 0.15f),
                EmissionEnergyMultiplier = 2.0f,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            };
            useCustomData = false;
        }

        _tracers = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = useCustomData,
            InstanceCount = MaxTracers,
            VisibleInstanceCount = 0,
            Mesh = mesh,
        };
        _tracersNode = new MultiMeshInstance3D
        {
            Name = "Tracers",
            Multimesh = _tracers,
            MaterialOverride = tracerMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = new Aabb(new Vector3(-50_000f, -50_000f, -50_000f), new Vector3(100_000f, 100_000f, 100_000f)),
            Visible = false,
        };
        AddChild(_tracersNode);

        Shader? spitfireTracerShader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_tracer.gdshader");
        if (spitfireTracerShader is not null)
        {
            _spitfireTracersMat = new ShaderMaterial
            {
                Shader = spitfireTracerShader,
                RenderPriority = 2,
            };
            _spitfireTracers = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                UseCustomData = true,
                InstanceCount = MaxTracers,
                VisibleInstanceCount = 0,
                Mesh = tracerMesh,
            };
            _spitfireTracersNode = new MultiMeshInstance3D
            {
                Name = "SpitfireTracers",
                Multimesh = _spitfireTracers,
                MaterialOverride = _spitfireTracersMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                CustomAabb = new Aabb(new Vector3(-50_000f, -50_000f, -50_000f), new Vector3(100_000f, 100_000f, 100_000f)),
                Visible = false,
            };
            AddChild(_spitfireTracersNode);
        }

        ArrayMesh singleRibbonMesh = BuildSingleRibbonTracerMesh();
        Shader? calibratedTracerShader = ResourceLoader.Load<Shader>("res://assets/shaders/tracer_streak.gdshader");
        if (calibratedTracerShader is not null)
        {
            _calibratedTracersMat = new ShaderMaterial
            {
                Shader = calibratedTracerShader,
                RenderPriority = 2,
            };
            _calibratedTracers = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                UseColors = true,
                UseCustomData = true,
                InstanceCount = MaxTracers,
                VisibleInstanceCount = 0,
                Mesh = singleRibbonMesh,
            };
            _calibratedTracersNode = new MultiMeshInstance3D
            {
                Name = "CalibratedTracers",
                Multimesh = _calibratedTracers,
                MaterialOverride = _calibratedTracersMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                CustomAabb = new Aabb(new Vector3(-50_000f, -50_000f, -50_000f), new Vector3(100_000f, 100_000f, 100_000f)),
                Visible = false,
            };
            AddChild(_calibratedTracersNode);
        }

        Shader? smokeRibbonShader = ResourceLoader.Load<Shader>("res://assets/shaders/tracer_smoke.gdshader");
        if (smokeRibbonShader is not null)
        {
            _tracerSmokeMat = new ShaderMaterial
            {
                Shader = smokeRibbonShader,
                RenderPriority = 1,
            };
            _tracerSmoke = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                UseCustomData = true,
                InstanceCount = MaxTracers,
                VisibleInstanceCount = 0,
                Mesh = singleRibbonMesh,
            };
            _tracerSmokeNode = new MultiMeshInstance3D
            {
                Name = "TracerSmokeRibbons",
                Multimesh = _tracerSmoke,
                MaterialOverride = _tracerSmokeMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                CustomAabb = new Aabb(new Vector3(-50_000f, -50_000f, -50_000f), new Vector3(100_000f, 100_000f, 100_000f)),
                Visible = false,
            };
            AddChild(_tracerSmokeNode);
        }
        if (Globe is not null)
        {
            _netStores = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                Mesh = new CapsuleMesh { Radius = 0.2f, Height = 1.5f },
                InstanceCount = GlobeNetProtocol.MaxEntities,
                VisibleInstanceCount = 0,
            };
            AddChild(new MultiMeshInstance3D { Name = "NetworkStores", Multimesh = _netStores,
                MaterialOverride = new StandardMaterial3D { AlbedoColor = new Color(0.23f, 0.26f, 0.19f) } });
        }

        BuildImpactVisuals();
        EnsureRenderSpaceTransform();
    }

    public void Bind(AircraftSimulator sim, AircraftSimulator[]? others = null)
    {
        EnsureRenderSpaceTransform();
        _lastOriginEpoch = RenderOrigin?.Epoch ?? -1;
        _sims.Clear();
        _sims.Add(sim);
        if (others is not null)
        {
            _sims.AddRange(others);
        }

        if (_simImpactCursors.Length < _sims.Count)
        {
            _simImpactCursors = new long[_sims.Count];
        }
        for (int s = 0; s < _sims.Count; s++)
        {
            _simImpactCursors[s] = _sims[s].Weapons.ImpactEventTotal;
        }
        ClearImpacts();

        foreach (TargetVisual visual in _targets)
        {
            RemoveChild(visual.Node);
            visual.Node.QueueFree();
        }

        _targets.Clear();

        var mesh = new BoxMesh { Size = new Vector3(4.0f, 3.0f, 6.0f) };
        foreach (DamageTarget target in sim.Weapons.Targets)
        {
            if (!target.Static)
            {
                continue;
            }

            var material = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.35f, 0.30f, 0.16f),
                Roughness = 0.9f,
            };
            var node = new MeshInstance3D
            {
                Name = "Target",
                Mesh = mesh,
                MaterialOverride = material,
                Position = CombatPosition(target.Position),
            };
            AddChild(node);
            _targets.Add(new TargetVisual { Target = target, Node = node, Material = material });
        }
    }

    /// <summary>
    /// Sets the defensive-gun systems whose rounds are drawn as tracers (spec 0011 S2b).
    /// The AI is stepped by the owner (the local sim in single player, the server in
    /// multiplayer); this only reads the projectile pool. An empty list is the pre-S2b
    /// behaviour (no gunner tracers).
    /// </summary>
    public void BindGunners(IEnumerable<GunnerSystem> gunners)
    {
        _gunners.Clear();
        foreach (GunnerSystem gunner in gunners)
        {
            _gunners.Add(gunner);
        }

        SyncGunnerImpactCursors();
    }

    public override void _Process(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("combat-visual");
        UpdateTracers(delta);
        UpdateImpacts(delta);
        UpdateTargets();
    }

    // Unified calibrated tracer & smoke pipeline lives in CombatVisual.Tracers.cs.
    // Payload-typed ballistic impact pipeline lives in CombatVisual.Impacts.cs.

    private static ArrayMesh BuildCrossedTracerMesh()
    {
        // Unit crossed-quad streak along +Z (-0.5 head -> +0.5 tail), width 1.0 across X/Y.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        void AddPlane(Vector3 a, Vector3 b, Vector3 c, Vector3 d, Vector3 n)
        {
            void Emit(Vector3 v, Vector2 uv)
            {
                st.SetNormal(n);
                st.SetUV(uv);
                st.AddVertex(v);
            }
            Emit(a, new Vector2(0.0f, 0.0f));
            Emit(b, new Vector2(0.0f, 1.0f));
            Emit(c, new Vector2(1.0f, 1.0f));
            Emit(a, new Vector2(0.0f, 0.0f));
            Emit(c, new Vector2(1.0f, 1.0f));
            Emit(d, new Vector2(1.0f, 0.0f));
        }

        AddPlane(
            new Vector3(-0.5f, 0.0f, -0.5f),
            new Vector3(0.5f, 0.0f, -0.5f),
            new Vector3(0.5f, 0.0f, 0.5f),
            new Vector3(-0.5f, 0.0f, 0.5f),
            Vector3.Up);
        AddPlane(
            new Vector3(0.0f, -0.5f, -0.5f),
            new Vector3(0.0f, 0.5f, -0.5f),
            new Vector3(0.0f, 0.5f, 0.5f),
            new Vector3(0.0f, -0.5f, 0.5f),
            Vector3.Right);

        return st.Commit();
    }

    /// <summary>
    /// Writes one tracer instance (crossed-quad tapered glow streak stretched from
    /// <paramref name="head"/> to <paramref name="tail"/>) at slot <paramref name="count"/>;
    /// the transform and custom data are set in place (zero allocation). The instance is
    /// hidden by the caller through <see cref="MultiMesh.VisibleInstanceCount"/>.
    /// </summary>
    private void AddTracer(
        Vector3 head, Vector3 tail, ref int count,
        float phase = 0.0f, float age = 0.0f, float opacity = 1.0f, float thicknessBoost = 1.0f)
    {
        if (count >= MaxTracers)
        {
            return;
        }

        Vector3 d = tail - head;
        float len = d.Length();
        if (len < 0.01f)
        {
            return;
        }

        Vector3 z = d / len;
        Vector3 helper = Mathf.Abs(z.Y) < 0.9f ? Vector3.Up : Vector3.Right;
        Vector3 x = z.Cross(helper).Normalized();
        Vector3 y = z.Cross(x);
        float w = TracerThickness * thicknessBoost;
        var basis = new Basis(x * w, y * w, z * len);
        _tracers.SetInstanceTransform(count, new Transform3D(basis, (head + tail) * 0.5f));
        if (_tracers.UseCustomData)
        {
            _tracers.SetInstanceCustomData(count, new Color(phase, age, opacity, 1.0f));
        }
        count++;
    }

    private void UpdateTargets()
    {
        bool refreshOrigin = RenderOrigin is not null && RenderOrigin.Epoch != _lastOriginEpoch;
        foreach (TargetVisual visual in _targets)
        {
            if (Globe is not null || refreshOrigin)
            {
                visual.Node.Position = CombatPosition(visual.Target.Position);
            }
            double fraction = visual.Target.MaxHealth > 0.0
                ? visual.Target.Health / visual.Target.MaxHealth
                : 0.0;

            if (!visual.Target.Alive)
            {
                visual.Material.AlbedoColor = new Color(0.06f, 0.05f, 0.05f);
                visual.Node.Scale = new Vector3(1.0f, 0.35f, 1.0f);
            }
            else
            {
                visual.Material.AlbedoColor = new Color(
                    (float)(0.55 - 0.35 * fraction),
                    (float)(0.18 + 0.25 * fraction),
                    (float)(0.10 + 0.08 * fraction));
            }
        }
        if (refreshOrigin && RenderOrigin is not null)
        {
            _lastOriginEpoch = RenderOrigin.Epoch;
        }
    }
}
