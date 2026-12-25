using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Defensive-gun muzzle flashes and aft-swept cordite smoke puffs (ADR-0045 Pillar B, Spec 0093).
/// Drives per-barrel tip flashes (with crossflow slipstream shearing), caliber-scaled cordite
/// smoke puffs, and daylight/night attenuation through <see cref="MuzzleFlashVisualModel"/>
/// (Archetype F), retiring the static 1.2 m / 60 ms additive disc. Zero per-frame allocations
/// and 0 draw calls (<c>Visible = false</c>) when idle.
/// </summary>
public sealed partial class GunnerVisual : Node3D
{
    private static readonly StringName NightFactorParam = "night_factor";
    private static readonly StringName SlipstreamShearParam = "slipstream_shear";
    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly Aabb WorldFxBounds = new(
        new Vector3(-50_000.0f, -50_000.0f, -50_000.0f),
        new Vector3(100_000.0f, 100_000.0f, 100_000.0f));

    private const int MaxTurretCorditePuffs = 128;
    private const int MaxRemoteTurretFlashes = 32;
    private const int MaxSpentBrassCasings = 96;

    private sealed class Binding
    {
        public required GunnerSystem Gunner { get; init; }
        public required Node3D Shooter { get; init; }
        public AircraftVisual? AircraftVisual { get; init; }
        public string[] MountNames = Array.Empty<string>();
        public int[] LastAmmo = Array.Empty<int>();
        public float[] Age = Array.Empty<float>();
        public float[] Duration = Array.Empty<float>();
        public float[] Phase = Array.Empty<float>();
        public bool[] Active = Array.Empty<bool>();
        public float[] CaliberMm = Array.Empty<float>();
        public MuzzleMountArchetype[] Archetypes = Array.Empty<MuzzleMountArchetype>();
        public int[] BarrelCount = Array.Empty<int>();
        public Node3D?[] RetractNodes = Array.Empty<Node3D?>();
        public Vector3 PrevShooterOrigin;
        public bool HasPrevOrigin;
    }

    private struct SpentBrassCasing
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public Vector3 Axis;
        public float Angle;
        public float SpinRate;
        public float Age;
        public float Lifetime;
        public float Scale;
    }

    private struct TurretCorditePuff
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public float Age;
        public float Lifetime;
        public float StartScale;
        public float EndScale;
        public float Seed;
        public float Opacity;
    }

    private struct RemoteTurretFlash
    {
        public bool Active;
        public Vector3 MuzzleWorld;
        public Vector3 AimDirWorld;
        public Vector3 AircraftVelWorld;
        public float CaliberMm;
        public float Age;
        public float Duration;
        public float Phase;
    }

    private readonly List<Binding> _bindings = new();
    private MultiMesh _flashes = null!;
    private MultiMeshInstance3D _flashesNode = null!;
    private ShaderMaterial _flashMat = null!;
    private int _flashPoolCapacity;
    private int _activeFlashes;
    private float _lastShaderNight = -1.0f;
    private float _lastShaderShear = -1.0f;

    private MultiMesh _corditeMm = null!;
    private MultiMeshInstance3D _corditeNode = null!;
    private ShaderMaterial _corditeMat = null!;
    private readonly TurretCorditePuff[] _cordite = new TurretCorditePuff[MaxTurretCorditePuffs];
    private int _corditeCursor;
    private bool _anyCorditeActive;
    private int _lastAtmoRevision = -1;

    private readonly RemoteTurretFlash[] _remoteFlashes = new RemoteTurretFlash[MaxRemoteTurretFlashes];
    private int _remoteFlashCursor;
    private bool _anyRemoteFlashes;

    private MultiMesh _brassMm = null!;
    private MultiMeshInstance3D _brassNode = null!;
    private readonly SpentBrassCasing[] _brass = new SpentBrassCasing[MaxSpentBrassCasings];
    private int _brassCursor;
    private bool _anyBrassActive;

    private uint _rng = 0x6A09E667u;

    /// <summary>Flashes lit on the last frame (the <c>[perf]</c> log).</summary>
    public int ActiveFlashCount => _activeFlashes;

    /// <summary>Turret cordite smoke puffs active on the last frame.</summary>
    public int ActiveCorditeCount { get; private set; }

    /// <summary>Spent brass shell casings tumbling in first-person gunner view on the last frame.</summary>
    public int ActiveBrassCount { get; private set; }

    public void Build()
    {
        Shader? flashShader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_muzzle_flash.gdshader");
        _flashMat = new ShaderMaterial
        {
            Shader = flashShader,
            RenderPriority = 3,
        };
        _flashPoolCapacity = MaxRemoteTurretFlashes;
        _flashes = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = _flashPoolCapacity,
            VisibleInstanceCount = 0,
            Mesh = SpitfireCombatFx.BuildMuzzleFlashUnitMesh(),
        };
        _flashesNode = new MultiMeshInstance3D
        {
            Name = "Flashes",
            Multimesh = _flashes,
            MaterialOverride = _flashMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = WorldFxBounds,
            Visible = false,
        };
        AddChild(_flashesNode);

        Shader? plumeShader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_fx_plume.gdshader");
        _corditeMat = new ShaderMaterial
        {
            Shader = plumeShader,
            RenderPriority = 1,
        };
        _corditeMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = MaxTurretCorditePuffs,
            VisibleInstanceCount = 0,
            Mesh = new QuadMesh { Size = Vector2.One },
        };
        _corditeNode = new MultiMeshInstance3D
        {
            Name = "TurretCorditePuffs",
            Multimesh = _corditeMm,
            MaterialOverride = _corditeMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = WorldFxBounds,
            Visible = false,
        };
        AddChild(_corditeNode);

        // Lightweight pooled brass shell casings for first-person gunner view (0 draw calls when idle).
        var brassMat = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.84f, 0.66f, 0.28f),
            Metallic = 0.88f,
            Roughness = 0.28f,
        };
        _brassMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            InstanceCount = MaxSpentBrassCasings,
            VisibleInstanceCount = 0,
            Mesh = new CylinderMesh
            {
                TopRadius = 0.0065f,
                BottomRadius = 0.0080f,
                Height = 0.068f,
                RadialSegments = 6,
                Rings = 1,
            },
        };
        _brassNode = new MultiMeshInstance3D
        {
            Name = "SpentBrassCasings",
            Multimesh = _brassMm,
            MaterialOverride = brassMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = WorldFxBounds,
            Visible = false,
        };
        AddChild(_brassNode);
        SetProcess(false);
    }

    /// <summary>
    /// Binds the gunner systems to their shooter nodes (the AI bombers and, when the
    /// player flies a bomber, the player's own aircraft). Rebuilds the per-barrel flash pool.
    /// </summary>
    public void Bind(IReadOnlyList<(GunnerSystem Gunner, Node3D Shooter)> shooters)
    {
        _bindings.Clear();
        int totalBarrels = 0;
        for (int s = 0; s < shooters.Count; s++)
        {
            (GunnerSystem gunner, Node3D shooter) = shooters[s];
            int mountCount = gunner.MountCount;
            var binding = new Binding
            {
                Gunner = gunner,
                Shooter = shooter,
                AircraftVisual = shooter as AircraftVisual,
                MountNames = new string[mountCount],
                LastAmmo = new int[mountCount],
                Age = new float[mountCount],
                Duration = new float[mountCount],
                Phase = new float[mountCount],
                Active = new bool[mountCount],
                CaliberMm = new float[mountCount],
                Archetypes = new MuzzleMountArchetype[mountCount],
                BarrelCount = new int[mountCount],
                RetractNodes = new Node3D?[mountCount],
            };
            for (int m = 0; m < mountCount; m++)
            {
                GunMountDefinition mountDef = gunner.MountDefinition(m);
                binding.MountNames[m] = mountDef.Name;
                binding.LastAmmo[m] = gunner.MountAmmo(m);
                int barrels = System.Math.Max(1, gunner.MountGunCount(m));
                binding.BarrelCount[m] = barrels;
                binding.CaliberMm[m] = MuzzleFlashVisualModel.InferCaliberMm(mountDef.Gun);
                binding.Archetypes[m] = MuzzleFlashVisualModel.DeriveTurretArchetype(mountDef.Gun.MuzzleArchetype);
                totalBarrels += barrels;

                string? retractName = gunner.MountRetractNode(m);
                if (!string.IsNullOrWhiteSpace(retractName) && IsInstanceValid(shooter))
                {
                    binding.RetractNodes[m] = shooter.FindChild(retractName, true, false) as Node3D;
                }
            }

            _bindings.Add(binding);
        }

        _flashPoolCapacity = System.Math.Max(MaxRemoteTurretFlashes, totalBarrels + MaxRemoteTurretFlashes);
        _flashes.InstanceCount = _flashPoolCapacity;
        _flashes.VisibleInstanceCount = 0;
        _flashesNode.Visible = false;
        SetProcess(_bindings.Count > 0 || _anyRemoteFlashes || _anyCorditeActive || _anyBrassActive);
    }

    /// <summary>
    /// Triggers one archetype-F turret flash and aft-swept cordite smoke puff for a remote
    /// multiplayer <c>TypeGunnerFire</c> event (Spec 0093 Step 4, zero heap allocations).
    /// </summary>
    public void TriggerRemoteTurretFlash(
        Vector3 muzzleWorld,
        Vector3 aimDirWorld,
        float caliberMm,
        Vector3 aircraftVelWorld)
    {
        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        float cal = caliberMm > 1.0f ? caliberMm : 12.7f;
        double tasMs = aircraftVelWorld.Length();
        Vector3 dir = aimDirWorld.LengthSquared() > 1e-6f ? aimDirWorld.Normalized() : Vector3.Forward;

        int slot = _remoteFlashCursor;
        _remoteFlashCursor = (_remoteFlashCursor + 1) % MaxRemoteTurretFlashes;
        _remoteFlashes[slot] = new RemoteTurretFlash
        {
            Active = true,
            MuzzleWorld = muzzleWorld,
            AimDirWorld = dir,
            AircraftVelWorld = aircraftVelWorld,
            CaliberMm = cal,
            Age = 0.0f,
            Duration = MuzzleFlashVisualModel.ComputeDurationSeconds(cal, sunElev),
            Phase = NextFloat(),
        };
        _anyRemoteFlashes = true;

        CorditePuffSample puff = MuzzleFlashVisualModel.EvaluateCorditePuff(
            MuzzleMountArchetype.BomberTurret, cal, tasMs, sunElev);
        Vector3 jitter = new((NextFloat() - 0.5f) * 1.0f, (NextFloat() - 0.5f) * 0.8f, (NextFloat() - 0.5f) * 1.0f);
        SpawnTurretCordite(
            muzzleWorld,
            aircraftVelWorld * puff.AftAdvectionFactor + dir * 2.4f + jitter,
            puff.LifetimeSeconds,
            puff.StartScaleMeters,
            puff.EndScaleMeters,
            puff.Opacity);

        SetProcess(true);
    }

    public override void _Process(double delta)
    {
        float dt = (float)System.Math.Clamp(delta, 0.0, 0.1);
        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        float night = MuzzleFlashVisualModel.ComputePhotopicNightFactor(sunElev);

        int atmoRev = SkyAtmosphereModel.CurrentRevision;
        if (atmoRev != _lastAtmoRevision)
        {
            _lastAtmoRevision = atmoRev;
            (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
            _corditeMat.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
        }

        int activeFlashes = 0;
        float maxShear = 0.0f;

        for (int b = 0; b < _bindings.Count; b++)
        {
            Binding binding = _bindings[b];
            if (!IsInstanceValid(binding.Shooter))
            {
                continue;
            }

            Transform3D shooter = binding.Shooter.GlobalTransform;
            Vector3 shooterVelWorld = Vector3.Zero;
            if (binding.HasPrevOrigin && dt > 1e-4f)
            {
                Vector3 rawVel = (shooter.Origin - binding.PrevShooterOrigin) / dt;
                float speed = rawVel.Length();
                // Ignore floating-origin rebase jumps (> 350 m/s single-frame step).
                shooterVelWorld = speed < 350.0f ? rawVel : (-shooter.Basis.Z) * 95.0f;
            }
            binding.PrevShooterOrigin = shooter.Origin;
            binding.HasPrevOrigin = true;

            double tasMs = shooterVelWorld.Length();
            float shear = MuzzleFlashVisualModel.ComputeSlipstreamFactor(tasMs);
            if (shear > maxShear) maxShear = shear;

            for (int m = 0; m < binding.Active.Length; m++)
            {
                int ammo = binding.Gunner.MountAmmo(m);
                bool fired = ammo < binding.LastAmmo[m];
                binding.LastAmmo[m] = ammo;

                float calMm = binding.CaliberMm[m];
                MuzzleMountArchetype archetype = binding.Archetypes[m];

                if (fired)
                {
                    binding.Active[m] = true;
                    binding.Age[m] = 0.0f;
                    binding.Duration[m] = MuzzleFlashVisualModel.ComputeDurationSeconds(calMm, sunElev);
                    binding.Phase[m] = NextFloat();
                }

                if (!binding.Active[m])
                {
                    continue;
                }

                float age = binding.Age[m];
                MuzzleFlashSample sample = MuzzleFlashVisualModel.EvaluateFlash(
                    archetype, calMm, tasMs, sunElev, age);
                binding.Age[m] = age + dt;
                if (!sample.Visible)
                {
                    binding.Active[m] = false;
                    continue;
                }
                if (binding.Age[m] >= sample.DurationSeconds)
                {
                    binding.Active[m] = false;
                }

                float retractDeltaY = 0.0f;
                Node3D? retractNode = binding.RetractNodes[m];
                if (retractNode is not null && IsInstanceValid(retractNode))
                {
                    Vec3 pivot = binding.Gunner.MountPivotBody(m);
                    retractDeltaY = retractNode.Position.Y - (float)(-pivot.Z);
                }

                Vec3 aimBody = binding.Gunner.MountAimDirBody(m);
                Vector3 aimLocal = new Vector3((float)aimBody.Y, (float)-aimBody.Z, (float)-aimBody.X);
                Vector3 aimWorld = (shooter.Basis * aimLocal).Normalized();
                if (aimWorld.LengthSquared() < 0.01f)
                {
                    aimWorld = -shooter.Basis.Z;
                }

                // Crossflow slipstream shearing: bend the turret flash axis slightly into the
                // oncoming relative airflow (-shooterVelWorld) when firing abeam or aft.
                Vector3 shearedDir = ComputeCrossflowShearedDirection(aimWorld, shooterVelWorld, shear);
                float calNorm = System.Math.Clamp((calMm - 7.7f) / (30.0f - 7.7f), 0.0f, 1.0f);
                CorditePuffSample puff = fired
                    ? MuzzleFlashVisualModel.EvaluateCorditePuff(archetype, calMm, tasMs, sunElev)
                    : default;

                int barrelCount = binding.BarrelCount[m];
                string mountName = binding.MountNames[m];
                AircraftVisual? av = binding.AircraftVisual;
                bool emitFirstPersonBrass = fired
                    && av is { IsFirstPersonCrewStationActive: true }
                    && string.Equals(av.ActiveCrewStationId, mountName, StringComparison.OrdinalIgnoreCase);

                for (int g = 0; g < barrelCount; g++)
                {
                    Vector3 world;
                    Vector3 barrelAimWorld = aimWorld;
                    if (av is not null
                        && av.TryGetStationMuzzleWorld(mountName, g, out Vector3 liveMuzzlePos, out Vector3 liveMuzzleDir))
                    {
                        world = liveMuzzlePos;
                        if (liveMuzzleDir.LengthSquared() > 0.01f)
                        {
                            barrelAimWorld = liveMuzzleDir;
                        }
                    }
                    else
                    {
                        Vec3 muzzle = binding.Gunner.MountBarrelMuzzleBody(m, g);
                        Vector3 local = new(
                            (float)muzzle.Y,
                            (float)-muzzle.Z + retractDeltaY,
                            (float)-muzzle.X);
                        world = shooter * local;
                    }

                    Vector3 barrelShearedDir = barrelAimWorld == aimWorld
                        ? shearedDir
                        : ComputeCrossflowShearedDirection(barrelAimWorld, shooterVelWorld, shear);

                    if (activeFlashes < _flashPoolCapacity)
                    {
                        float phase = (binding.Phase[m] + g * 0.29f) % 1.0f;
                        Basis basis = BuildAimedFlashBasis(
                            barrelShearedDir, phase, sample.TransverseRadiusMeters, sample.ForwardLengthMeters);
                        _flashes.SetInstanceTransform(activeFlashes, new Transform3D(basis, world));
                        _flashes.SetInstanceCustomData(
                            activeFlashes,
                            new Color(sample.Intensity, calNorm, phase, 0.0f));
                        activeFlashes++;
                    }

                    if (fired)
                    {
                        Vector3 jitter = new(
                            (NextFloat() - 0.5f) * 0.9f,
                            (NextFloat() - 0.5f) * 0.7f,
                            (NextFloat() - 0.5f) * 0.9f);
                        // Crossflow-sheared cordite puff: retains puff.AftAdvectionFactor of bomber velocity
                        // so relative to the bomber it streams straight aft along the slipstream.
                        SpawnTurretCordite(
                            world,
                            shooterVelWorld * puff.AftAdvectionFactor + barrelAimWorld * 2.2f + jitter,
                            puff.LifetimeSeconds,
                            puff.StartScaleMeters,
                            puff.EndScaleMeters,
                            puff.Opacity);

                        if (emitFirstPersonBrass)
                        {
                            SpawnSpentBrassCasing(av!, mountName, g, calMm, shooter, binding.Gunner.MountPivotBody(m), retractDeltaY, barrelAimWorld, shooterVelWorld);
                        }
                    }
                }
            }
        }

        if (_anyRemoteFlashes)
        {
            bool anyRemoteLeft = false;
            for (int r = 0; r < MaxRemoteTurretFlashes; r++)
            {
                if (!_remoteFlashes[r].Active)
                {
                    continue;
                }

                float age = _remoteFlashes[r].Age;
                double tasMs = _remoteFlashes[r].AircraftVelWorld.Length();
                float shear = MuzzleFlashVisualModel.ComputeSlipstreamFactor(tasMs);
                if (shear > maxShear) maxShear = shear;

                MuzzleFlashSample sample = MuzzleFlashVisualModel.EvaluateFlash(
                    MuzzleMountArchetype.BomberTurret, _remoteFlashes[r].CaliberMm, tasMs, sunElev, age);
                _remoteFlashes[r].Age = age + dt;

                if (!sample.Visible)
                {
                    _remoteFlashes[r].Active = false;
                    continue;
                }
                if (_remoteFlashes[r].Age >= sample.DurationSeconds)
                {
                    _remoteFlashes[r].Active = false;
                }
                else
                {
                    anyRemoteLeft = true;
                }

                if (activeFlashes < _flashPoolCapacity)
                {
                    Vector3 shearedDir = ComputeCrossflowShearedDirection(
                        _remoteFlashes[r].AimDirWorld, _remoteFlashes[r].AircraftVelWorld, shear);
                    float calNorm = System.Math.Clamp((_remoteFlashes[r].CaliberMm - 7.7f) / (30.0f - 7.7f), 0.0f, 1.0f);
                    Basis basis = BuildAimedFlashBasis(
                        shearedDir, _remoteFlashes[r].Phase, sample.TransverseRadiusMeters, sample.ForwardLengthMeters);
                    _flashes.SetInstanceTransform(activeFlashes, new Transform3D(basis, _remoteFlashes[r].MuzzleWorld));
                    _flashes.SetInstanceCustomData(
                        activeFlashes,
                        new Color(sample.Intensity, calNorm, _remoteFlashes[r].Phase, 0.0f));
                    activeFlashes++;
                }
            }
            _anyRemoteFlashes = anyRemoteLeft;
        }

        if (MathF.Abs(night - _lastShaderNight) > 1e-3f)
        {
            _lastShaderNight = night;
            _flashMat.SetShaderParameter(NightFactorParam, night);
        }
        if (MathF.Abs(maxShear - _lastShaderShear) > 5e-3f)
        {
            _lastShaderShear = maxShear;
            _flashMat.SetShaderParameter(SlipstreamShearParam, maxShear);
        }

        _activeFlashes = activeFlashes;
        if (activeFlashes > 0 || _flashesNode.Visible)
        {
            _flashes.VisibleInstanceCount = activeFlashes;
            _flashesNode.Visible = activeFlashes > 0;
        }

        UploadTurretCordite(dt);
        UploadSpentBrassCasings(dt);

        if (_bindings.Count == 0 && !_anyRemoteFlashes && !_anyCorditeActive && !_anyBrassActive && activeFlashes == 0)
        {
            SetProcess(false);
        }
    }

    private static Vector3 ComputeCrossflowShearedDirection(
        Vector3 aimWorld, Vector3 aircraftVelWorld, float shear)
    {
        if (shear <= 0.01f || aircraftVelWorld.LengthSquared() < 1.0f)
        {
            return aimWorld;
        }

        Vector3 airflowDir = (-aircraftVelWorld).Normalized();
        // Crossflow perpendicular to the barrel bends the expanding gas plume downstream.
        Vector3 crossflow = airflowDir - aimWorld * airflowDir.Dot(aimWorld);
        float bend = System.Math.Clamp(shear * 0.38f, 0.0f, 0.45f);
        return (aimWorld + crossflow * bend).Normalized();
    }

    private static Basis BuildAimedFlashBasis(Vector3 forwardDir, float phase, float radius, float length)
    {
        // Unit muzzle flash mesh extends along -Z (forward along barrel).
        Vector3 zAxis = -forwardDir;
        Vector3 helper = Mathf.Abs(zAxis.Y) < 0.9f ? Vector3.Up : Vector3.Right;
        Vector3 xAxis = helper.Cross(zAxis).Normalized();
        Vector3 yAxis = zAxis.Cross(xAxis);

        float ang = phase * Mathf.Tau;
        float ca = MathF.Cos(ang);
        float sa = MathF.Sin(ang);
        Vector3 rx = xAxis * ca + yAxis * sa;
        Vector3 ry = -xAxis * sa + yAxis * ca;
        return new Basis(rx * radius, ry * radius, zAxis * length);
    }

    private void SpawnTurretCordite(
        Vector3 pos, Vector3 vel, float lifetime, float startScale, float endScale, float opacity)
    {
        int idx = _corditeCursor;
        _corditeCursor = (_corditeCursor + 1) % MaxTurretCorditePuffs;
        _cordite[idx] = new TurretCorditePuff
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Lifetime = lifetime,
            StartScale = startScale,
            EndScale = endScale,
            Seed = NextFloat(),
            Opacity = opacity,
        };
        _anyCorditeActive = true;
    }

    private void UploadTurretCordite(float dt)
    {
        if (!_anyCorditeActive)
        {
            ActiveCorditeCount = 0;
            return;
        }

        int visible = 0;
        float drag = MathF.Exp(-2.6f * dt);
        for (int i = 0; i < MaxTurretCorditePuffs; i++)
        {
            if (!_cordite[i].Active)
            {
                continue;
            }

            _cordite[i].Age += dt;
            if (_cordite[i].Age >= _cordite[i].Lifetime)
            {
                _cordite[i].Active = false;
                continue;
            }

            _cordite[i].Vel *= drag;
            _cordite[i].Pos += _cordite[i].Vel * dt;
            float normAge = _cordite[i].Age / _cordite[i].Lifetime;
            float scale = Mathf.Lerp(_cordite[i].StartScale, _cordite[i].EndScale, MathF.Sqrt(normAge));

            _corditeMm.SetInstanceTransform(visible, new Transform3D(Basis.FromScale(Vector3.One * scale), _cordite[i].Pos));
            _corditeMm.SetInstanceCustomData(visible, new Color(normAge, 2.0f, _cordite[i].Seed, _cordite[i].Opacity));
            visible++;
        }

        _anyCorditeActive = visible > 0;
        ActiveCorditeCount = visible;
        _corditeMm.VisibleInstanceCount = visible;
        _corditeNode.Visible = visible > 0;
    }

    private void SpawnSpentBrassCasing(
        AircraftVisual av,
        string mountName,
        int barrelIndex,
        float caliberMm,
        in Transform3D shooter,
        Vec3 pivotBody,
        float retractDeltaY,
        Vector3 aimWorld,
        Vector3 shooterVelWorld)
    {
        Vector3 ejectPos;
        Vector3 ejectDir;
        Vector3 upDir;
        if (!av.TryGetStationEjectWorld(mountName, barrelIndex, out ejectPos, out ejectDir, out _, out upDir))
        {
            Vector3 pivotLocal = new((float)pivotBody.Y, (float)-pivotBody.Z + retractDeltaY, (float)-pivotBody.X);
            Vector3 pivotWorld = shooter * pivotLocal;
            upDir = shooter.Basis.Y.Normalized();
            Vector3 rightDir = aimWorld.Cross(upDir);
            rightDir = rightDir.LengthSquared() > 1e-4f ? rightDir.Normalized() : shooter.Basis.X.Normalized();
            float sideSign = (barrelIndex & 1) == 0 ? 1.0f : -1.0f;
            ejectPos = pivotWorld - aimWorld * 0.14f - upDir * 0.06f + rightDir * (0.07f * sideSign);
            ejectDir = (rightDir * (0.68f * sideSign) - upDir * 0.52f - aimWorld * 0.30f).Normalized();
        }

        float scale = caliberMm >= 18.0f ? 1.45f : (caliberMm >= 11.5f ? 1.0f : 0.65f);
        float speed = 1.15f + NextFloat() * 0.95f;
        Vector3 velJitter = new(
            (NextFloat() - 0.5f) * 0.55f,
            (NextFloat() - 0.5f) * 0.45f,
            (NextFloat() - 0.5f) * 0.55f);
        Vector3 axis = new Vector3(NextFloat() - 0.5f, NextFloat() - 0.5f, NextFloat() - 0.5f);
        axis = axis.LengthSquared() > 1e-4f ? axis.Normalized() : Vector3.Right;

        int slot = _brassCursor;
        _brassCursor = (_brassCursor + 1) % MaxSpentBrassCasings;
        _brass[slot] = new SpentBrassCasing
        {
            Active = true,
            Pos = ejectPos,
            Vel = shooterVelWorld + ejectDir * speed + upDir * (0.25f + NextFloat() * 0.35f) + velJitter,
            Axis = axis,
            Angle = NextFloat() * Mathf.Tau,
            SpinRate = 14.0f + NextFloat() * 16.0f,
            Age = 0.0f,
            Lifetime = 0.70f + NextFloat() * 0.45f,
            Scale = scale,
        };
        _anyBrassActive = true;
    }

    private void UploadSpentBrassCasings(float dt)
    {
        if (!_anyBrassActive)
        {
            ActiveBrassCount = 0;
            return;
        }

        int visible = 0;
        Vector3 gravityStep = new(0.0f, -9.81f * dt, 0.0f);
        for (int i = 0; i < MaxSpentBrassCasings; i++)
        {
            if (!_brass[i].Active)
            {
                continue;
            }

            _brass[i].Age += dt;
            if (_brass[i].Age >= _brass[i].Lifetime)
            {
                _brass[i].Active = false;
                continue;
            }

            _brass[i].Vel += gravityStep;
            _brass[i].Pos += _brass[i].Vel * dt;
            _brass[i].Angle += _brass[i].SpinRate * dt;

            float s = _brass[i].Scale;
            Basis b = new Basis(_brass[i].Axis, _brass[i].Angle).ScaledLocal(new Vector3(s, s, s));
            _brassMm.SetInstanceTransform(visible, new Transform3D(b, _brass[i].Pos));
            visible++;
        }

        _anyBrassActive = visible > 0;
        ActiveBrassCount = visible;
        _brassMm.VisibleInstanceCount = visible;
        _brassNode.Visible = visible > 0;
    }

    private float NextFloat()
    {
        uint x = _rng;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        _rng = x;
        return (x & 0x00FFFFFFu) * (1.0f / 16777216.0f);
    }
}
