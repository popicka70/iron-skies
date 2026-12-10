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
    private NetGlobeEntity[] _netEntities = [];
    private double _netAge;
    private MultiMesh? _netStores;
    private byte _netLocalPlayer;

    internal void SetNetEntities(NetGlobeEntity[] entities, byte localPlayer)
    {
        _netEntities = entities;
        _netLocalPlayer = localPlayer;
        _netAge = 0;
    }

    private Vector3 CombatPosition(Vec3 position) =>
        Globe?.EcefPosition(position) ?? SimBridge.ToGodot(position);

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
    /// tracer line as the fixed guns. The server owns the AI in multiplayer; here the
    /// list is the local player's and every AI bomber's <see cref="GunnerSystem"/>.
    /// </summary>
    private readonly List<GunnerSystem> _gunners = new();

    /// <summary>
    /// Transient tracer streaks for remote gunner fire (spec 0011 S2b goal 4): the server
    /// broadcasts each fire event (it owns the AI); the client draws a short-lived streak at
    /// the muzzle. In single player the gunner projectiles are drawn from the pool instead.
    /// </summary>
    private readonly List<TransientTracer> _transients = new();

    private sealed class TransientTracer
    {
        public Vector3 Head;
        public Vector3 Tail;
        public double Timer;
    }

    /// <summary>
    /// Tracer streaks are drawn as one pooled <see cref="MultiMesh"/> (a single draw call):
    /// each round is one stretched box instance, the transforms are rewritten in place and
    /// <see cref="MultiMesh.VisibleInstanceCount"/> limits the drawn instances. Nothing is
    /// allocated per frame (spec 0011 S2b rework goal 1: the old per-frame
    /// <see cref="ImmediateMesh"/> rebuild + per-round pool rescans cost ~6x frame time).
    /// </summary>
    private MultiMesh _tracers = null!;
    private MultiMeshInstance3D _tracersNode = null!;
    private MultiMesh? _spitfireTracers;
    private MultiMeshInstance3D? _spitfireTracersNode;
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
            tracerMaterial = new ShaderMaterial
            {
                Shader = tracerShader,
                RenderPriority = 2,
            };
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
            var spitMat = new ShaderMaterial
            {
                Shader = spitfireTracerShader,
                RenderPriority = 2,
            };
            _spitfireTracers = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                UseCustomData = true,
                InstanceCount = 2048,
                VisibleInstanceCount = 0,
                Mesh = tracerMesh,
            };
            _spitfireTracersNode = new MultiMeshInstance3D
            {
                Name = "SpitfireTracers",
                Multimesh = _spitfireTracers,
                MaterialOverride = spitMat,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                CustomAabb = new Aabb(new Vector3(-50_000f, -50_000f, -50_000f), new Vector3(100_000f, 100_000f, 100_000f)),
                Visible = false,
            };
            AddChild(_spitfireTracersNode);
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
    }

    public void Bind(AircraftSimulator sim, AircraftSimulator[]? others = null)
    {
        if (Globe is not null)
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }
        _sims.Clear();
        _sims.Add(sim);
        if (others is not null)
        {
            _sims.AddRange(others);
        }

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
    }

    /// <summary>
    /// Spawns a short-lived tracer streak for a remote gunner fire event (spec 0011 S2b
    /// goal 4). <paramref name="head"/>/<paramref name="tail"/> are render-space (Godot)
    /// points; the streak fades over a few frames. The server owns the AI; this is the
    /// client's only view of a bomber it does not simulate.
    /// </summary>
    public void SpawnGunnerTracer(Vector3 head, Vector3 tail)
    {
        _transients.Add(new TransientTracer { Head = head, Tail = tail, Timer = 0.12 });
    }

    public override void _Process(double delta)
    {
        UpdateTracers(delta);
        UpdateTargets();
    }

    private void UpdateTracers(double delta)
    {
        // Age the remote-fire streaks (spec 0011 S2b goal 4) and drop the expired ones.
        for (int t = _transients.Count - 1; t >= 0; t--)
        {
            _transients[t].Timer -= delta;
            if (_transients[t].Timer <= 0.0)
            {
                _transients.RemoveAt(t);
            }
        }

        int count = 0;
        int spitfireCount = 0;

        // Fixed-gun rounds: all aircraft using Showcase Combat FX use period-calibrated
        // tracer belting (1-in-4 cannon yellow-white, 1-in-5 MG crimson-orange) with luminous
        // crossed-quad streaks. Spitfire LF Mk IX additionally preserves its exact C-wing
        // barrel muzzle-origin blend onto the authoritative ballistic path.
        for (int s = 0; s < _sims.Count; s++)
        {
            AircraftSimulator sim = _sims[s];
            bool showcaseFx = _spitfireTracers is not null
                && AircraftVisual.UsesShowcaseCombatFx(sim.Definition.Id);
            bool isSpitfireMk9 = string.Equals(sim.Definition.Id, "spitfire-mk9", System.StringComparison.Ordinal);
            for (int p = 0; p < sim.Weapons.Projectiles.Count; p++)
            {
                Projectile projectile = sim.Weapons.Projectiles[p];
                if (showcaseFx)
                {
                    double projMassKg = projectile.SlotIndex >= 0 && projectile.SlotIndex < sim.Weapons.SlotCount
                        ? sim.Weapons.SlotDefinition(projectile.SlotIndex).ProjectileMassKg
                        : 0.046;
                    var style = FleetCombatFxModel.ClassifyTracer(
                        sim.Definition.Id, projectile.SlotIndex, projectile.RoundIndex, projMassKg);
                    if (style.Kind == SpitfireCombatFxModel.TracerKind.None)
                    {
                        continue;
                    }

                    Vector3 head = CombatPosition(projectile.Position);
                    // Never extend a brand-new tracer streak backward behind the gun muzzle.
                    double tailSec = System.Math.Min(projectile.Age, style.TailSeconds);
                    if (tailSec < 0.002)
                    {
                        continue;
                    }
                    Vector3 tail = CombatPosition(
                        projectile.Position - projectile.Velocity * tailSec);
                    if (isSpitfireMk9)
                    {
                        float blend = SpitfireCombatFxModel.ComputeMuzzleBlendWeight(projectile.Age);
                        if (blend > 0.001f && projectile.SlotIndex >= 0 && projectile.SlotIndex < sim.Weapons.SlotCount)
                        {
                            // Smoothly blend visual origin from C-wing barrel tip to authoritative ballistic path.
                            var visMuzzle = SpitfireCombatFxModel.GetVisualMuzzleGodot(projectile.SlotIndex, projectile.RoundIndex);
                            Vec3 visBody = new(-visMuzzle.Z, visMuzzle.X, -visMuzzle.Y);
                            Vec3 simBody = sim.Weapons.SlotDefinition(projectile.SlotIndex).MuzzleOffsetBody;
                            Vec3 deltaWorld = sim.State.Orientation.Rotate(visBody - simBody);
                            Vector3 shift = (CombatPosition(sim.State.Position + deltaWorld)
                                - CombatPosition(sim.State.Position)) * blend;
                            head += shift;
                            tail += shift;
                        }
                    }
                    AddSpitfireTracer(
                        head,
                        tail,
                        style.ThicknessM,
                        style.Kind == SpitfireCombatFxModel.TracerKind.BrowningMg ? 1.0f : 0.0f,
                        (float)projectile.Age,
                        ref spitfireCount);
                    continue;
                }

                Vector3 gHead = CombatPosition(projectile.Position);
                double gTailSec = System.Math.Min(projectile.Age, 0.02);
                if (gTailSec < 0.002)
                {
                    continue;
                }
                Vector3 gTail = CombatPosition(
                    projectile.Position - projectile.Velocity * gTailSec);
                float phase = (projectile.RoundIndex * 0.37f) % 1.0f;
                AddTracer(gHead, gTail, ref count, phase, (float)projectile.Age, 1.0f);
            }
        }

        // Defensive-gun rounds (spec 0011 S2b): every Nth round is drawn as a tracer, per
        // the period belt practice (USAAF .50 1 in 5, RAF .303 1 in 4-5). The projectile
        // pool is authoritative (the server in multiplayer); this walks the slots once
        // (O(capacity)) — the old per-round id/pos/vel rescans were O(n²) (rework goal 1).
        for (int g = 0; g < _gunners.Count; g++)
        {
            GunnerSystem gunner = _gunners[g];
            int capacity = gunner.ProjectileCapacity;
            for (int slot = 0; slot < capacity; slot++)
            {
                if (!gunner.TryGetProjectile(slot, out int id, out Vec3 position, out Vec3 velocity))
                {
                    continue;
                }

                if (id % TracerEveryNth != 0)
                {
                    continue;
                }

                Vector3 head = CombatPosition(position);
                Vector3 tail = CombatPosition(position - velocity * 0.02);
                float phase = ((id / TracerEveryNth) * 0.37f) % 1.0f;
                AddTracer(head, tail, ref count, phase, 0.0f, 1.0f);
            }
        }

        // Remote gunner fire (spec 0011 S2b goal 4): the server owns the AI and broadcasts
        // each shot; the client draws the same head+tail streak from the event alone.
        for (int t = 0; t < _transients.Count; t++)
        {
            float fade = Mathf.Clamp((float)(_transients[t].Timer / 0.12), 0.0f, 1.0f);
            float phase = (t * 0.37f) % 1.0f;
            AddTracer(_transients[t].Head, _transients[t].Tail, ref count, phase, 0.0f, fade);
        }

        if (Globe is { } globe && _netStores is { } stores)
        {
            _netAge += delta;
            int activeStores = 0;
            if (_netAge < 0.25)
            {
                foreach (NetGlobeEntity entity in _netEntities)
                {
                    Vec3 position = entity.Position + entity.Velocity * System.Math.Min(_netAge, 1 / 30.0);
                    Vector3 head = globe.EcefPosition(position);
                    if (entity.Kind == NetGlobeEntityKind.Round)
                    {
                        float phase = (count * 0.37f) % 1.0f;
                        AddTracer(head, globe.EcefPosition(position - entity.Velocity * 0.02), ref count, phase, (float)_netAge, 1.0f);
                    }
                    else if (entity.Kind == NetGlobeEntityKind.Store && entity.Owner != _netLocalPlayer)
                    {
                        Vector3 y = globe.EcefVector(entity.Velocity).Normalized();
                        if (y == Vector3.Zero) y = Vector3.Down;
                        Vector3 x = y.Cross(Mathf.Abs(y.Y) > 0.9f ? Vector3.Right : Vector3.Up).Normalized();
                        stores.SetInstanceTransform(activeStores++,
                            new Transform3D(new Basis(x, y, x.Cross(y)), head));
                    }
                }
            }
            stores.VisibleInstanceCount = activeStores;
        }
        _tracers.VisibleInstanceCount = count;
        _tracersNode.Visible = count > 0;
        if (_spitfireTracers is not null && _spitfireTracersNode is not null)
        {
            _spitfireTracers.VisibleInstanceCount = spitfireCount;
            _spitfireTracersNode.Visible = spitfireCount > 0;
        }
        _tracerCount = count + spitfireCount;
    }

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

    private void AddSpitfireTracer(
        Vector3 head, Vector3 tail, float thickness, float isMg, float age, ref int count)
    {
        if (_spitfireTracers is null || count >= _spitfireTracers.InstanceCount)
        {
            return;
        }

        Vector3 d = tail - head;
        float len = d.Length();
        if (len < 0.05f)
        {
            return;
        }

        Vector3 z = d / len;
        Vector3 helper = Mathf.Abs(z.Y) < 0.9f ? Vector3.Up : Vector3.Right;
        Vector3 x = z.Cross(helper).Normalized();
        Vector3 y = z.Cross(x);
        var basis = new Basis(x * thickness, y * thickness, z * len);
        _spitfireTracers.SetInstanceTransform(count, new Transform3D(basis, (head + tail) * 0.5f));
        _spitfireTracers.SetInstanceCustomData(count, new Color(isMg, age, 0.0f, 1.0f));
        count++;
    }

    /// <summary>
    /// Writes one tracer instance (crossed-quad tapered glow streak stretched from
    /// <paramref name="head"/> to <paramref name="tail"/>) at slot <paramref name="count"/>;
    /// the transform and custom data are set in place (zero allocation). The instance is
    /// hidden by the caller through <see cref="MultiMesh.VisibleInstanceCount"/>.
    /// </summary>
    private void AddTracer(
        Vector3 head, Vector3 tail, ref int count,
        float phase = 0.0f, float age = 0.0f, float opacity = 1.0f)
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
        var basis = new Basis(x * TracerThickness, y * TracerThickness, z * len);
        _tracers.SetInstanceTransform(count, new Transform3D(basis, (head + tail) * 0.5f));
        if (_tracers.UseCustomData)
        {
            _tracers.SetInstanceCustomData(count, new Color(phase, age, opacity, 1.0f));
        }
        count++;
    }

    private void UpdateTargets()
    {
        foreach (TargetVisual visual in _targets)
        {
            if (Globe is not null)
                visual.Node.Position = Globe.EcefPosition(visual.Target.Position);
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
    }
}
