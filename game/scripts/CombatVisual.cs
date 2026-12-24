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

    /// <summary>
    /// Pooled ballistic impact FX (ground dirt kick-up, 20/30 mm HE flash &amp; earth plumes,
    /// water columns + expanding surface foam rings, and armor spark bursts). Preallocated
    /// fixed arrays + batched <see cref="MultiMesh"/> nodes: 0 B per-frame allocations and
    /// strictly 0 draw calls (<c>Visible = false</c>) whenever active impact count is 0.
    /// </summary>
    private const int MaxActiveImpacts = 192;
    private const int MaxImpactPlumeInstances = MaxActiveImpacts * 3;
    private const int MaxImpactRingInstances = MaxActiveImpacts;
    private const int MaxTrackedGunners = 16;

    private struct ActiveImpact
    {
        public Vec3 SimPosition;
        public BallisticImpactVisualKind Kind;
        public float AgeSeconds;
        public float DurationSeconds;
        public float CaliberMm;
        public float Seed;
        public bool Explosive;
        public bool FrozenDemo;
    }

    private struct TrackedGunnerSlot
    {
        public bool Active;
        public int Id;
        public Vec3 Position;
        public Vec3 Velocity;
        public float AgeEstimate;
    }

    private readonly ActiveImpact[] _impacts = new ActiveImpact[MaxActiveImpacts];
    private int _activeImpactCount;
    private int _impactOverwriteCursor;
    private long _impactSequence;
    private long[] _simImpactCursors = new long[32];
    private TrackedGunnerSlot[]? _gunnerTrack;
    private int _trackedGunnerCount;
    private Func<Vec3, bool>? _isWaterSurface;
    private Func<Vec3, double>? _groundHeightAt;

    private MultiMesh? _impactPlumes;
    private MultiMeshInstance3D? _impactPlumesNode;
    private MultiMesh? _impactRings;
    private MultiMeshInstance3D? _impactRingsNode;
    private ShaderMaterial? _impactMat;
    private int _lastImpactAtmoRevision = -1;
    private int _activeImpactPlumeCount;
    private int _activeImpactRingCount;

    /// <summary>Number of currently live ballistic impact effects (0 when idle).</summary>
    public int ActiveImpactCount => _activeImpactCount;

    /// <summary>Total MultiMesh instances drawn for ballistic impacts on the last frame (0 when idle).</summary>
    public int ActiveImpactInstanceCount => _activeImpactPlumeCount + _activeImpactRingCount;

    /// <summary>
    /// Registers cached terrain surface queries used to classify ground vs ocean/river
    /// water impacts (and defensive gunner ground strikes) in both flat and <c>--globe</c>
    /// modes without per-frame allocations.
    /// </summary>
    public void SetSurfaceQueries(
        Func<Vec3, bool>? isWaterSurface,
        Func<Vec3, double>? groundHeightAt = null)
    {
        _isWaterSurface = isWaterSurface;
        _groundHeightAt = groundHeightAt;
    }

    /// <summary>Clears all active ballistic impact effects and hides impact MultiMeshes immediately.</summary>
    public void ClearImpacts()
    {
        _activeImpactCount = 0;
        _impactOverwriteCursor = 0;
        _activeImpactPlumeCount = 0;
        _activeImpactRingCount = 0;
        if (_impactPlumes is not null)
        {
            _impactPlumes.VisibleInstanceCount = 0;
        }
        if (_impactPlumesNode is not null)
        {
            _impactPlumesNode.Visible = false;
        }
        if (_impactRings is not null)
        {
            _impactRings.VisibleInstanceCount = 0;
        }
        if (_impactRingsNode is not null)
        {
            _impactRingsNode.Visible = false;
        }
    }

    /// <summary>
    /// Spawns a frozen deterministic impact for <c>--demo-strafe-impacts</c> showcase captures.
    /// Unused during normal live flight or tests.
    /// </summary>
    public void SpawnDemoImpact(
        Vec3 simPosition,
        BallisticImpactVisualKind kind,
        float ageSeconds,
        float caliberMm,
        bool explosive,
        float seed)
    {
        float cal = BallisticImpactFxModel.SanitizeCaliberMm(caliberMm);
        float dur = BallisticImpactFxModel.ComputeDurationSeconds(kind, cal, explosive, seed);
        float clampedAge = Mathf.Clamp(ageSeconds, 0.0f, System.MathF.Max(0.01f, dur - 0.01f));
        InsertImpact(new ActiveImpact
        {
            SimPosition = simPosition,
            Kind = kind,
            AgeSeconds = clampedAge,
            DurationSeconds = dur,
            CaliberMm = cal,
            Seed = seed,
            Explosive = explosive,
            FrozenDemo = true,
        });
    }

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

    private void BuildImpactVisuals()
    {
        Shader? impactShader = ResourceLoader.Load<Shader>("res://assets/shaders/ballistic_impact_fx.gdshader");
        if (impactShader is null)
        {
            return;
        }

        _impactMat = new ShaderMaterial
        {
            Shader = impactShader,
            RenderPriority = 3,
        };
        _lastImpactAtmoRevision = -1;

        var hugeBounds = new Aabb(
            new Vector3(-50_000f, -50_000f, -50_000f),
            new Vector3(100_000f, 100_000f, 100_000f));

        _impactPlumes = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxImpactPlumeInstances,
            VisibleInstanceCount = 0,
            Mesh = BuildBaseAnchoredQuadMesh(),
        };
        _impactPlumesNode = new MultiMeshInstance3D
        {
            Name = "BallisticImpactPlumes",
            Multimesh = _impactPlumes,
            MaterialOverride = _impactMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = hugeBounds,
            Visible = false,
        };
        AddChild(_impactPlumesNode);

        _impactRings = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxImpactRingInstances,
            VisibleInstanceCount = 0,
            Mesh = BuildHorizontalRingQuadMesh(),
        };
        _impactRingsNode = new MultiMeshInstance3D
        {
            Name = "BallisticImpactRings",
            Multimesh = _impactRings,
            MaterialOverride = _impactMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = hugeBounds,
            Visible = false,
        };
        AddChild(_impactRingsNode);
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

        _trackedGunnerCount = System.Math.Min(_gunners.Count, MaxTrackedGunners);
        if (_trackedGunnerCount > 0)
        {
            int needed = _trackedGunnerCount * 512;
            if (_gunnerTrack is null || _gunnerTrack.Length < needed)
            {
                _gunnerTrack = new TrackedGunnerSlot[needed];
            }
            else
            {
                Array.Clear(_gunnerTrack, 0, needed);
            }
        }
    }

    public override void _Process(double delta)
    {
        UpdateTracers(delta);
        UpdateImpacts(delta);
        UpdateTargets();
    }

    // Unified calibrated tracer & smoke pipeline lives in CombatVisual.Tracers.cs.

    private static ArrayMesh BuildBaseAnchoredQuadMesh()
    {
        // Unit vertical quad: X in [-0.5, +0.5], Y in [0.0, 1.0], Z = 0.
        // UV.y = 0 at base (ground/water contact), UV.y = 1 at crest.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        void Emit(Vector3 v, Vector2 uv)
        {
            st.SetNormal(Vector3.Back);
            st.SetUV(uv);
            st.AddVertex(v);
        }

        Vector3 bl = new(-0.5f, 0.0f, 0.0f);
        Vector3 br = new(0.5f, 0.0f, 0.0f);
        Vector3 tr = new(0.5f, 1.0f, 0.0f);
        Vector3 tl = new(-0.5f, 1.0f, 0.0f);

        Emit(bl, new Vector2(0.0f, 0.0f));
        Emit(br, new Vector2(1.0f, 0.0f));
        Emit(tr, new Vector2(1.0f, 1.0f));
        Emit(bl, new Vector2(0.0f, 0.0f));
        Emit(tr, new Vector2(1.0f, 1.0f));
        Emit(tl, new Vector2(0.0f, 1.0f));
        return st.Commit();
    }

    private static ArrayMesh BuildHorizontalRingQuadMesh()
    {
        // Horizontal unit quad on X-Z plane (Y = 0) for expanding water foam splash rings.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        void Emit(Vector3 v, Vector2 uv)
        {
            st.SetNormal(Vector3.Up);
            st.SetUV(uv);
            st.AddVertex(v);
        }

        Vector3 a = new(-0.5f, 0.0f, -0.5f);
        Vector3 b = new(0.5f, 0.0f, -0.5f);
        Vector3 c = new(0.5f, 0.0f, 0.5f);
        Vector3 d = new(-0.5f, 0.0f, 0.5f);

        Emit(a, new Vector2(0.0f, 0.0f));
        Emit(b, new Vector2(1.0f, 0.0f));
        Emit(c, new Vector2(1.0f, 1.0f));
        Emit(a, new Vector2(0.0f, 0.0f));
        Emit(c, new Vector2(1.0f, 1.0f));
        Emit(d, new Vector2(0.0f, 1.0f));
        return st.Commit();
    }

    private void InsertImpact(in ActiveImpact impact)
    {
        int slot;
        if (_activeImpactCount < MaxActiveImpacts)
        {
            slot = _activeImpactCount++;
        }
        else
        {
            slot = _impactOverwriteCursor;
            _impactOverwriteCursor = (_impactOverwriteCursor + 1) % MaxActiveImpacts;
        }
        _impacts[slot] = impact;
    }

    private void SpawnLiveImpact(Vec3 simPosition, ProjectileImpactKind hitKind, double caliberMm, bool explosive)
    {
        bool isWater = hitKind == ProjectileImpactKind.Ground
            && (_isWaterSurface?.Invoke(simPosition) ?? false);
        BallisticImpactVisualKind kind = BallisticImpactFxModel.ClassifyImpact(
            hitKind, isWater, caliberMm, explosive);
        float cal = BallisticImpactFxModel.SanitizeCaliberMm(caliberMm);
        long seq = _impactSequence++;
        float seed = BallisticImpactFxModel.HashSeed(simPosition.X, simPosition.Y, simPosition.Z, seq);
        float duration = BallisticImpactFxModel.ComputeDurationSeconds(kind, cal, explosive, seed);

        InsertImpact(new ActiveImpact
        {
            SimPosition = simPosition,
            Kind = kind,
            AgeSeconds = 0.0f,
            DurationSeconds = duration,
            CaliberMm = cal,
            Seed = seed,
            Explosive = explosive,
            FrozenDemo = false,
        });
    }

    private void DrainWeaponImpacts()
    {
        for (int s = 0; s < _sims.Count; s++)
        {
            WeaponSystem weapons = _sims[s].Weapons;
            long total = weapons.ImpactEventTotal;
            long cursor = _simImpactCursors[s];
            if (total < cursor)
            {
                cursor = 0;
            }
            if (total == cursor)
            {
                continue;
            }

            long oldest = total - weapons.ImpactEventCount;
            if (cursor < oldest)
            {
                cursor = oldest;
            }

            for (long seq = cursor; seq < total; seq++)
            {
                if (weapons.TryGetImpactEvent(seq, out ProjectileImpactEvent evt))
                {
                    SpawnLiveImpact(evt.Position, evt.Kind, evt.CaliberMm, evt.Explosive);
                }
            }
            _simImpactCursors[s] = total;
        }
    }

    private void DrainGunnerImpacts(float dt)
    {
        if (_trackedGunnerCount <= 0 || _gunnerTrack is null)
        {
            return;
        }

        const int maxImpactsPerFrame = 12;
        int spawnedThisFrame = 0;
        int gunnerLimit = System.Math.Min(_trackedGunnerCount, _gunners.Count);
        for (int g = 0; g < gunnerLimit; g++)
        {
            GunnerSystem gunner = _gunners[g];
            int capacity = System.Math.Min(gunner.ProjectileCapacity, 512);
            int baseIdx = g * 512;
            int hitCount = gunner.HitCount;

            for (int slot = 0; slot < capacity; slot++)
            {
                ref TrackedGunnerSlot prev = ref _gunnerTrack[baseIdx + slot];
                bool nowActive = gunner.TryGetProjectile(slot, out int id, out Vec3 pos, out Vec3 vel);

                if (prev.Active && (!nowActive || id != prev.Id) && spawnedThisFrame < maxImpactsPerFrame)
                {
                    if (prev.AgeEstimate < 3.65f)
                    {
                        bool targetHit = false;
                        for (int h = 0; h < hitCount; h++)
                        {
                            if (gunner.HitRoundId(h) == prev.Id)
                            {
                                targetHit = true;
                                break;
                            }
                        }

                        Vec3 predicted = prev.Position + prev.Velocity * 0.015;
                        if (!targetHit)
                        {
                            targetHit = IsNearAnyTarget(predicted);
                        }

                        if (targetHit)
                        {
                            SpawnLiveImpact(predicted, ProjectileImpactKind.Target, 12.7, explosive: false);
                            spawnedThisFrame++;
                        }
                        else if (Globe is null && _groundHeightAt is not null)
                        {
                            double groundZ = _groundHeightAt(predicted);
                            if (prev.Velocity.Z < -1.0 && predicted.Z <= groundZ + 28.0)
                            {
                                SpawnLiveImpact(
                                    new Vec3(predicted.X, predicted.Y, groundZ),
                                    ProjectileImpactKind.Ground,
                                    12.7,
                                    explosive: false);
                                spawnedThisFrame++;
                            }
                        }
                    }
                }

                if (nowActive)
                {
                    float nextAge = (prev.Active && prev.Id == id) ? prev.AgeEstimate + dt : 0.0f;
                    prev.Active = true;
                    prev.Id = id;
                    prev.Position = pos;
                    prev.Velocity = vel;
                    prev.AgeEstimate = nextAge;
                }
                else
                {
                    prev.Active = false;
                }
            }
        }
    }

    private bool IsNearAnyTarget(Vec3 pos)
    {
        const double hitRadiusSq = 16.0 * 16.0;
        for (int s = 0; s < _sims.Count; s++)
        {
            Vec3 d = _sims[s].State.Position - pos;
            if (d.LengthSquared <= hitRadiusSq)
            {
                return true;
            }
        }
        for (int t = 0; t < _targets.Count; t++)
        {
            DamageTarget target = _targets[t].Target;
            double r = target.Radius + 8.0;
            Vec3 d = target.Position - pos;
            if (d.LengthSquared <= r * r)
            {
                return true;
            }
        }
        return false;
    }

    private void SyncImpactAtmosphereUniforms()
    {
        if (_impactMat is null)
        {
            return;
        }

        int rev = SkyAtmosphereModel.CurrentRevision;
        if (rev == _lastImpactAtmoRevision)
        {
            return;
        }
        _lastImpactAtmoRevision = rev;

        SkyAtmosphereState atm = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
        float night = CombatLightingModel.ComputeNightFactor(atm.SunElevationDegrees);

        _impactMat.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
        _impactMat.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(atm.DirectionalLightColor));
        _impactMat.SetShaderParameter(SunEnergyParam, atm.DirectionalLightEnergy);
        _impactMat.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(atm.SkyHorizonColor));
        _impactMat.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(atm.SkyTopColor));
        _impactMat.SetShaderParameter(NightFactorParam, night);
    }

    private void UpdateImpacts(double delta)
    {
        if (_impactPlumes is null || _impactPlumesNode is null
            || _impactRings is null || _impactRingsNode is null)
        {
            return;
        }

        float dt = (float)delta;
        if (!float.IsFinite(dt) || dt < 0.0f)
        {
            dt = 0.0f;
        }

        DrainWeaponImpacts();
        DrainGunnerImpacts(dt);

        if (_activeImpactCount == 0)
        {
            _activeImpactPlumeCount = 0;
            _activeImpactRingCount = 0;
            if (_impactPlumesNode.Visible)
            {
                _impactPlumes.VisibleInstanceCount = 0;
                _impactPlumesNode.Visible = false;
            }
            if (_impactRingsNode.Visible)
            {
                _impactRings.VisibleInstanceCount = 0;
                _impactRingsNode.Visible = false;
            }
            return;
        }

        SyncImpactAtmosphereUniforms();
        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;

        int plumeCount = 0;
        int ringCount = 0;

        for (int i = _activeImpactCount - 1; i >= 0; i--)
        {
            ref ActiveImpact impact = ref _impacts[i];
            if (!impact.FrozenDemo)
            {
                impact.AgeSeconds = BallisticImpactFxModel.AdvanceAge(
                    impact.AgeSeconds, dt, impact.DurationSeconds, out bool stillActive);
                if (!stillActive)
                {
                    _activeImpactCount--;
                    if (i < _activeImpactCount)
                    {
                        _impacts[i] = _impacts[_activeImpactCount];
                    }
                    continue;
                }
            }

            BallisticImpactSample sample = BallisticImpactFxModel.Evaluate(
                impact.Kind,
                impact.AgeSeconds,
                impact.CaliberMm,
                impact.Explosive,
                sunElev,
                impact.Seed);
            if (!sample.Active)
            {
                if (!impact.FrozenDemo)
                {
                    _activeImpactCount--;
                    if (i < _activeImpactCount)
                    {
                        _impacts[i] = _impacts[_activeImpactCount];
                    }
                }
                continue;
            }

            Vector3 basePos = CombatPosition(impact.SimPosition);
            Vector3 up = Globe is { } globe
                ? globe.EcefVector(impact.SimPosition.NormalizedOrZero()).Normalized()
                : Vector3.Up;
            if (up.LengthSquared() < 0.01f)
            {
                up = Vector3.Up;
            }
            Vector3 helper = Mathf.Abs(up.Y) < 0.9f ? Vector3.Up : Vector3.Right;
            Vector3 east = helper.Cross(up).Normalized();
            Vector3 north = up.Cross(east).Normalized();

            float calNorm = Mathf.Clamp((impact.CaliberMm - 7.7f) / 22.3f, 0.0f, 1.0f);
            float seed2 = (impact.Seed + 0.371f) % 1.0f;

            switch (sample.Kind)
            {
                case BallisticImpactVisualKind.GroundDirt:
                {
                    EmitPlumeInstance(
                        ref plumeCount, basePos, east, up, north,
                        sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                        new Color(sample.NormalizedAge, 0.0f, impact.Seed, sample.PlumeOpacity),
                        new Color(0.0f, 0.0f, sample.NightVisibilityBoost, calNorm));
                    EmitPlumeInstance(
                        ref plumeCount, basePos + up * (sample.PlumeRiseMeters * 0.35f), east, up, north,
                        sample.PlumeWidthMeters * 1.48f, sample.PlumeHeightMeters * 0.56f,
                        new Color(sample.NormalizedAge, 0.0f, seed2, sample.PlumeOpacity * 0.78f),
                        new Color(0.0f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    break;
                }

                case BallisticImpactVisualKind.GroundHeBurst:
                {
                    EmitPlumeInstance(
                        ref plumeCount, basePos, east, up, north,
                        sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                        new Color(sample.NormalizedAge, 1.0f, impact.Seed, sample.PlumeOpacity),
                        new Color(sample.FlashIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    EmitPlumeInstance(
                        ref plumeCount, basePos + up * (sample.PlumeRiseMeters * 0.30f), east, up, north,
                        sample.PlumeWidthMeters * 1.45f, sample.PlumeHeightMeters * 0.58f,
                        new Color(sample.NormalizedAge, 1.0f, seed2, sample.PlumeOpacity * 0.82f),
                        new Color(sample.FlashIntensity * 0.70f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    if (sample.FlashIntensity > 0.01f && sample.FlashRadiusMeters > 0.05f)
                    {
                        float flashDiam = sample.FlashRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * (sample.FlashRadiusMeters * 0.36f), east, up, north,
                            flashDiam, flashDiam,
                            new Color(sample.NormalizedAge, 5.0f, impact.Seed, 1.0f),
                            new Color(sample.FlashIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    break;
                }

                case BallisticImpactVisualKind.WaterColumn:
                {
                    EmitPlumeInstance(
                        ref plumeCount, basePos, east, up, north,
                        sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                        new Color(sample.NormalizedAge, 2.0f, impact.Seed, sample.PlumeOpacity),
                        new Color(0.0f, 0.0f, sample.NightVisibilityBoost, calNorm));
                    EmitPlumeInstance(
                        ref plumeCount, basePos, east, up, north,
                        sample.PlumeWidthMeters * 1.65f, sample.PlumeHeightMeters * 0.44f,
                        new Color(sample.NormalizedAge, 2.0f, seed2, sample.PlumeOpacity * 0.84f),
                        new Color(0.0f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    if (sample.RingOpacity > 0.005f && sample.RingRadiusMeters > 0.1f && ringCount < MaxImpactRingInstances)
                    {
                        float ringDiam = sample.RingRadiusMeters * 2.0f;
                        var ringBasis = new Basis(east * ringDiam, up, north * ringDiam);
                        _impactRings.SetInstanceTransform(ringCount, new Transform3D(ringBasis, basePos + up * 0.14f));
                        _impactRings.SetInstanceCustomData(ringCount, new Color(sample.NormalizedAge, 4.0f, impact.Seed, sample.RingOpacity));
                        _impactRings.SetInstanceColor(ringCount, new Color(0.0f, 0.0f, sample.NightVisibilityBoost, calNorm));
                        ringCount++;
                    }
                    break;
                }

                case BallisticImpactVisualKind.ArmorSparks:
                {
                    if (sample.PlumeOpacity > 0.005f)
                    {
                        EmitPlumeInstance(
                            ref plumeCount, basePos + up * sample.PlumeRiseMeters, east, up, north,
                            sample.PlumeWidthMeters, sample.PlumeHeightMeters,
                            new Color(sample.NormalizedAge, 3.0f, seed2, sample.PlumeOpacity),
                            new Color(sample.FlashIntensity * 0.65f, 1.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    if (sample.SparkIntensity > 0.01f && sample.SparkRadiusMeters > 0.05f)
                    {
                        float sparkDiam = sample.SparkRadiusMeters * 2.0f;
                        EmitPlumeInstance(
                            ref plumeCount, basePos, east, up, north,
                            sparkDiam, sparkDiam,
                            new Color(sample.NormalizedAge, 3.0f, impact.Seed, 1.0f),
                            new Color(sample.SparkIntensity, 0.0f, sample.NightVisibilityBoost, calNorm));
                    }
                    break;
                }
            }
        }

        _impactPlumes.VisibleInstanceCount = plumeCount;
        _impactPlumesNode.Visible = plumeCount > 0;
        _impactRings.VisibleInstanceCount = ringCount;
        _impactRingsNode.Visible = ringCount > 0;
        _activeImpactPlumeCount = plumeCount;
        _activeImpactRingCount = ringCount;
    }

    private void EmitPlumeInstance(
        ref int count,
        Vector3 position,
        Vector3 east,
        Vector3 up,
        Vector3 north,
        float width,
        float height,
        Color customData,
        Color colorData)
    {
        if (_impactPlumes is null || count >= MaxImpactPlumeInstances)
        {
            return;
        }

        var basis = new Basis(east * width, up * height, north * width);
        _impactPlumes.SetInstanceTransform(count, new Transform3D(basis, position));
        _impactPlumes.SetInstanceCustomData(count, customData);
        _impactPlumes.SetInstanceColor(count, colorData);
        count++;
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
