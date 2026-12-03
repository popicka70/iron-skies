using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Client-side combat presentation: tracer lines from the authoritative projectile list
/// and simple target boxes whose colour reflects health. Nothing here affects hit
/// resolution; the simulation owns that.
/// </summary>
public sealed partial class CombatVisual : Node3D
{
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

    private ImmediateMesh _tracers = null!;
    private StandardMaterial3D _tracerMaterial = null!;

    public void Build()
    {
        _tracers = new ImmediateMesh();
        _tracerMaterial = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.62f, 0.18f),
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
        };
        AddChild(new MeshInstance3D
        {
            Name = "Tracers",
            Mesh = _tracers,
            MaterialOverride = _tracerMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
    }

    public void Bind(AircraftSimulator sim, AircraftSimulator[]? others = null)
    {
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
                Position = SimBridge.ToGodot(target.Position),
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
        _tracers.ClearSurfaces();

        // Age the remote-fire streaks (spec 0011 S2b goal 4) and drop the expired ones.
        for (int t = _transients.Count - 1; t >= 0; t--)
        {
            _transients[t].Timer -= delta;
            if (_transients[t].Timer <= 0.0)
            {
                _transients.RemoveAt(t);
            }
        }

        bool any = _transients.Count > 0;
        foreach (AircraftSimulator sim in _sims)
        {
            if (sim.Weapons.Projectiles.Count > 0)
            {
                any = true;
                break;
            }
        }

        if (!any)
        {
            for (int g = 0; g < _gunners.Count; g++)
            {
                if (_gunners[g].ActiveProjectileCount > 0)
                {
                    any = true;
                    break;
                }
            }
        }

        if (!any)
        {
            return;
        }

        _tracers.SurfaceBegin(Mesh.PrimitiveType.Lines, _tracerMaterial);
        foreach (AircraftSimulator sim in _sims)
        {
            foreach (Projectile projectile in sim.Weapons.Projectiles)
            {
                Vector3 head = SimBridge.ToGodot(projectile.Position);
                Vector3 tail = SimBridge.ToGodot(projectile.Position - projectile.Velocity * 0.02);
                _tracers.SurfaceAddVertex(head);
                _tracers.SurfaceAddVertex(tail);
            }
        }

        // Defensive-gun rounds (spec 0011 S2b): the same head+tail streak as a fixed gun,
        // so a bomber's tracers read identically. The projectile pool is authoritative
        // (the server in multiplayer); this only reads it.
        for (int g = 0; g < _gunners.Count; g++)
        {
            GunnerSystem gunner = _gunners[g];
            int count = gunner.ActiveProjectileCount;
            for (int p = 0; p < count; p++)
            {
                Vector3 head = SimBridge.ToGodot(gunner.ProjectilePositionAt(p));
                Vector3 tail = SimBridge.ToGodot(
                    gunner.ProjectilePositionAt(p) - gunner.ProjectileVelocityAt(p) * 0.02);
                _tracers.SurfaceAddVertex(head);
                _tracers.SurfaceAddVertex(tail);
            }
        }

        // Remote gunner fire (spec 0011 S2b goal 4): the server owns the AI and broadcasts
        // each shot; the client draws the same head+tail streak from the event alone.
        for (int t = 0; t < _transients.Count; t++)
        {
            _tracers.SurfaceAddVertex(_transients[t].Head);
            _tracers.SurfaceAddVertex(_transients[t].Tail);
        }

        _tracers.SurfaceEnd();
    }

    private void UpdateTargets()
    {
        foreach (TargetVisual visual in _targets)
        {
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
