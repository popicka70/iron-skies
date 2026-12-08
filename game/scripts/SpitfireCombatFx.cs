using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Spitfire LF Mk IX showcase combat, battle-damage, and atmospheric condensation effects
/// (Protected, ADR-0015). Opt-in per aircraft (<c>AircraftVisual.UsesShowcaseCombatFx</c>),
/// zero per-frame managed allocations, cached <see cref="StringName"/> uniforms, and 0 draw
/// calls when all effects are below threshold.
///
/// <para>Owns:
/// 1. Wing-gun muzzle flashes (2x 20 mm Hispano Mk II + 4x C-wing Browning ports),
/// 2. Falling brass cartridge cases &amp; disintegrating steel belt links from under-wing chutes,
/// 3. Lingering cordite gun-bay smoke,
/// 4. Metallic hit sparks at real ballistic hit points,
/// 5. Progressive battle-damage continuous volumetric ribbons (white pressurized radiator
///    glycol steam, black engine oil smoke) + flickering engine cowling fire driven
///    read-only from <see cref="DamageModel"/>,
/// 6. Continuous world-space ribbon trails for high-g wingtip vortices and high-altitude
///    Schmidt-Appleman exhaust contrails.</para>
/// </summary>
public sealed partial class SpitfireCombatFx : Node3D
{
    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly Aabb WorldFxBounds = new(
        new Vector3(-50_000.0f, -50_000.0f, -50_000.0f),
        new Vector3(100_000.0f, 100_000.0f, 100_000.0f));

    // Fixed-capacity pools (pre-allocated once in Build; zero per-frame heap allocations).
    private const int MuzzleNodeCount = 6; // 0:L-20mm, 1:R-20mm, 2:L-MG-in, 3:L-MG-out, 4:R-MG-in, 5:R-MG-out
    private const int MaxCases = 180;
    private const int MaxPlumes = 96; // Near-source cordite wisps & engine cowling fire
    private const int MaxSparks = 48;
    private const int VortexSamplesPerTip = 72;
    private const int ContrailSamples = 140;
    private const int DamageRibbonSamples = 80;
    private const int MaxRibbonSegments =
        (VortexSamplesPerTip - 1) * 2
        + (ContrailSamples - 1)
        + (DamageRibbonSamples - 1) * 3
        + 6; // live tip segments + starboard glycol + port glycol + engine oil smoke

    private struct CaseParticle
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public Vector3 Euler;
        public Vector3 Spin;
        public float Age;
        public float Lifetime;
        public Vector3 Scale;
        public Color Tint;
    }

    private struct PlumeParticle
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public float Age;
        public float Lifetime;
        public float StartScale;
        public float EndScale;
        public float Kind; // 0=glycol wisp, 1=oil wisp, 2=cordite, 3=fire
        public float Seed;
        public float Opacity;
    }

    private struct SparkParticle
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public float Age;
        public float Lifetime;
    }

    private struct TrailSample
    {
        public Vector3 Pos;
        public float Age;
        public float Intensity;
        public float DistU;
        public bool Valid;
    }

    // Muzzle flash local state (attached to aircraft).
    private readonly float[] _muzzleTimer = new float[MuzzleNodeCount];
    private readonly float[] _muzzleDuration = new float[MuzzleNodeCount];
    private readonly float[] _muzzlePhase = new float[MuzzleNodeCount];
    private readonly int[] _lastSlotFired = new int[4];
    private bool _weaponTrackingInit;
    private int _lastHitTotal;

    // World-space top-level container (rebased seamlessly on 4 km floating-origin shifts).
    private Node3D _worldRoot = null!;
    private bool _hasPrevPose;
    private Vec3 _prevSimPos;
    private Vector3 _prevRenderOriginPos;

    // Pooled MultiMesh visuals (1 draw call each, hidden when 0 visible instances).
    private MultiMeshInstance3D _muzzleNode = null!;
    private MultiMesh _muzzleMm = null!;

    private MultiMeshInstance3D _casesNode = null!;
    private MultiMesh _casesMm = null!;
    private readonly CaseParticle[] _cases = new CaseParticle[MaxCases];
    private int _caseCursor;

    private MultiMeshInstance3D _plumesNode = null!;
    private MultiMesh _plumesMm = null!;
    private ShaderMaterial _plumesMat = null!;
    private readonly PlumeParticle[] _plumes = new PlumeParticle[MaxPlumes];
    private int _plumeCursor;

    private MultiMeshInstance3D _sparksNode = null!;
    private MultiMesh _sparksMm = null!;
    private readonly SparkParticle[] _sparks = new SparkParticle[MaxSparks];
    private int _sparkCursor;

    // Unified continuous volumetric ribbon MultiMesh (1 draw call for vortices, contrails, glycol, oil smoke).
    private MultiMeshInstance3D _ribbonNode = null!;
    private MultiMesh _ribbonMm = null!;
    private ShaderMaterial _ribbonMat = null!;

    private readonly TrailSample[] _vortexLeft = new TrailSample[VortexSamplesPerTip];
    private readonly TrailSample[] _vortexRight = new TrailSample[VortexSamplesPerTip];
    private int _vortexHead = -1;
    private int _vortexCount;
    private float _vortexSampleAccum;
    private float _vortexDistU;

    private readonly TrailSample[] _contrail = new TrailSample[ContrailSamples];
    private int _contrailHead = -1;
    private int _contrailCount;
    private float _contrailSampleAccum;
    private float _contrailDistU;

    private readonly TrailSample[] _glycolStbd = new TrailSample[DamageRibbonSamples];
    private readonly TrailSample[] _glycolPort = new TrailSample[DamageRibbonSamples];
    private int _glycolHead = -1;
    private int _glycolCount;
    private float _glycolSampleAccum;
    private float _glycolDistU;

    private readonly TrailSample[] _oilSmoke = new TrailSample[DamageRibbonSamples];
    private int _oilHead = -1;
    private int _oilCount;
    private float _oilSampleAccum;
    private float _oilDistU;

    // Emission timers & deterministic PRNG (visual-only, never touches sim RNG).
    private float _fireAccum;
    private uint _rng = 0x5A17F19Eu;

    // Cached sun lookup for directional top/bottom shading on vapour/smoke/contrails.
    private DirectionalLight3D? _sceneSun;
    private bool _sunLookedUp;

    /// <summary>Last computed prop-tip vapour intensity (0..1) for AircraftVisual's prop-blur shader.</summary>
    public float LastPropTipVapour { get; private set; }

    /// <summary>Optional relative humidity override (0..1; negative = derive from WeatherPreset).</summary>
    public double HumidityOverride { get; set; } = -1.0;

    /// <summary>Enables/disables high-altitude exhaust contrails (set false by <c>--no-contrails</c>).</summary>
    public bool ContrailsEnabled { get; set; } = true;

    /// <summary>Last active counts for telemetry/verification.</summary>
    public int ActiveMuzzleFlashes { get; private set; }
    public int ActiveCases { get; private set; }
    public int ActivePlumes { get; private set; }
    public int ActiveRibbonSegments { get; private set; }

    private static readonly Vector3[] MuzzlePositions =
    {
        ToVec3(SpitfireCombatFxModel.CannonMuzzleLeft),
        ToVec3(SpitfireCombatFxModel.CannonMuzzleRight),
        ToVec3(SpitfireCombatFxModel.MgInnerPortLeft),
        ToVec3(SpitfireCombatFxModel.MgOuterPortLeft),
        ToVec3(SpitfireCombatFxModel.MgInnerPortRight),
        ToVec3(SpitfireCombatFxModel.MgOuterPortRight),
    };

    private static Vector3 ToVec3(SpitfireCombatFxModel.Vec3F v) => new(v.X, v.Y, v.Z);

    public void Build()
    {
        Name = "SpitfireCombatFx";

        _worldRoot = new Node3D
        {
            Name = "SpitfireCombatFxWorld",
            TopLevel = true,
            GlobalTransform = Transform3D.Identity,
        };
        AddChild(_worldRoot);

        BuildMuzzleFlashes();
        BuildSpentCases();
        BuildPlumes();
        BuildSparks();
        BuildRibbons();
    }

    public void SetCockpitView(bool active)
    {
        _ = active;
    }

    public void ResetState()
    {
        Array.Clear(_muzzleTimer);
        Array.Clear(_cases);
        Array.Clear(_plumes);
        Array.Clear(_sparks);
        Array.Clear(_vortexLeft);
        Array.Clear(_vortexRight);
        Array.Clear(_contrail);
        Array.Clear(_glycolStbd);
        Array.Clear(_glycolPort);
        Array.Clear(_oilSmoke);
        _vortexHead = -1;
        _vortexCount = 0;
        _contrailHead = -1;
        _contrailCount = 0;
        _glycolHead = -1;
        _glycolCount = 0;
        _oilHead = -1;
        _oilCount = 0;
        _weaponTrackingInit = false;
        _hasPrevPose = false;
        _lastHitTotal = 0;
        LastPropTipVapour = 0.0f;

        if (_muzzleNode is not null) _muzzleNode.Visible = false;
        if (_casesNode is not null) _casesNode.Visible = false;
        if (_plumesNode is not null) _plumesNode.Visible = false;
        if (_sparksNode is not null) _sparksNode.Visible = false;
        if (_ribbonNode is not null) _ribbonNode.Visible = false;
    }

    public void UpdateFrom(
        AircraftSimulator sim,
        Transform3D aircraftGlobalTransform,
        double delta,
        DamageTarget? target = null,
        double relativeHumidity = 0.55)
    {
        if (delta <= 0.0 || !double.IsFinite(delta))
        {
            return;
        }

        float dt = (float)Math.Min(delta, 0.1);
        double rh = HumidityOverride >= 0.0 ? Math.Clamp(HumidityOverride, 0.0, 1.0) : relativeHumidity;

        SyncFloatingOrigin(sim.State.Position, aircraftGlobalTransform.Origin);
        UpdateSunUniforms();

        Vector3 aircraftVelWorld = SimBridge.ToGodot(sim.State.VelocityEnu);
        UpdateWeapons(sim.Weapons, aircraftGlobalTransform, aircraftVelWorld, dt);
        UpdateHitSparks(target, aircraftGlobalTransform, aircraftVelWorld, dt);
        UpdateDamagePlumes(sim, aircraftGlobalTransform, aircraftVelWorld, dt);
        UpdateCondensation(sim, aircraftGlobalTransform, rh, dt);
        UploadRibbons(aircraftGlobalTransform);
        UploadCases(dt);
        UploadPlumes(dt);
        UploadSparks(dt);
    }

    // -----------------------------------------------------------------------
    // Pool builders
    // -----------------------------------------------------------------------

    private void BuildMuzzleFlashes()
    {
        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_muzzle_flash.gdshader");
        var mat = new ShaderMaterial
        {
            Shader = shader,
            RenderPriority = 3,
        };
        _muzzleMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = MuzzleNodeCount,
            VisibleInstanceCount = 0,
            Mesh = BuildMuzzleFlashUnitMesh(),
        };
        _muzzleNode = new MultiMeshInstance3D
        {
            Name = "SpitfireMuzzleFlashes",
            Multimesh = _muzzleMm,
            MaterialOverride = mat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = new Aabb(new Vector3(-6f, -3f, -6f), new Vector3(12f, 6f, 12f)),
            Visible = false,
        };
        AddChild(_muzzleNode);
    }

    private static ArrayMesh BuildMuzzleFlashUnitMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        Color plumeCol = new(0.0f, 0.0f, 0.0f, 1.0f);
        for (int p = 0; p < 2; p++)
        {
            float ang = p == 0 ? 0.35f : 0.35f + Mathf.Pi * 0.5f;
            Vector3 w = new(Mathf.Cos(ang) * 0.38f, Mathf.Sin(ang) * 0.38f, 0.0f);
            Vector3 n = new(-Mathf.Sin(ang), Mathf.Cos(ang), 0.0f);
            EmitQuad(st, -w, w, new Vector3(w.X, w.Y, -1.0f), new Vector3(-w.X, -w.Y, -1.0f), n, plumeCol);
        }

        Color starCol = new(1.0f, 0.0f, 0.0f, 1.0f);
        const float sr = 0.44f;
        const float sz = -0.10f;
        EmitQuad(
            st,
            new Vector3(-sr, -sr, sz),
            new Vector3(sr, -sr, sz),
            new Vector3(sr, sr, sz),
            new Vector3(-sr, sr, sz),
            Vector3.Forward,
            starCol);

        return st.Commit();
    }

    private void BuildSpentCases()
    {
        var cyl = new CylinderMesh
        {
            TopRadius = 0.5f,
            BottomRadius = 0.5f,
            Height = 1.0f,
            RadialSegments = 8,
            Rings = 1,
        };
        var mat = new StandardMaterial3D
        {
            VertexColorUseAsAlbedo = true,
            AlbedoColor = Colors.White,
            Metallic = 0.88f,
            Roughness = 0.24f,
        };
        _casesMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            InstanceCount = MaxCases,
            VisibleInstanceCount = 0,
            Mesh = cyl,
        };
        _casesNode = new MultiMeshInstance3D
        {
            Name = "SpitfireSpentCases",
            Multimesh = _casesMm,
            MaterialOverride = mat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = WorldFxBounds,
            Visible = false,
        };
        _worldRoot.AddChild(_casesNode);
    }

    private void BuildPlumes()
    {
        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_fx_plume.gdshader");
        _plumesMat = new ShaderMaterial
        {
            Shader = shader,
            RenderPriority = 1,
        };
        _plumesMat.SetShaderParameter(SunDirParam, new Vector3(0.4f, 0.7f, 0.5f));
        _plumesMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = MaxPlumes,
            VisibleInstanceCount = 0,
            Mesh = new QuadMesh { Size = Vector2.One },
        };
        _plumesNode = new MultiMeshInstance3D
        {
            Name = "SpitfireDamagePlumes",
            Multimesh = _plumesMm,
            MaterialOverride = _plumesMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = WorldFxBounds,
            Visible = false,
        };
        _worldRoot.AddChild(_plumesNode);
    }

    private void BuildSparks()
    {
        var mat = new StandardMaterial3D
        {
            AlbedoColor = new Color(1.0f, 0.86f, 0.42f),
            EmissionEnabled = true,
            Emission = new Color(1.0f, 0.72f, 0.24f),
            EmissionEnergyMultiplier = 3.5f,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            BlendMode = BaseMaterial3D.BlendModeEnum.Add,
        };
        _sparksMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            InstanceCount = MaxSparks,
            VisibleInstanceCount = 0,
            Mesh = new BoxMesh { Size = Vector3.One },
        };
        _sparksNode = new MultiMeshInstance3D
        {
            Name = "SpitfireHitSparks",
            Multimesh = _sparksMm,
            MaterialOverride = mat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = WorldFxBounds,
            Visible = false,
        };
        _worldRoot.AddChild(_sparksNode);
    }

    private void BuildRibbons()
    {
        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_condensation.gdshader");
        _ribbonMat = new ShaderMaterial
        {
            Shader = shader,
            RenderPriority = 1,
        };
        _ribbonMat.SetShaderParameter(SunDirParam, new Vector3(0.4f, 0.7f, 0.5f));
        _ribbonMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = MaxRibbonSegments,
            VisibleInstanceCount = 0,
            Mesh = BuildCrossedRibbonSegmentMesh(),
        };
        _ribbonNode = new MultiMeshInstance3D
        {
            Name = "SpitfireCondensation",
            Multimesh = _ribbonMm,
            MaterialOverride = _ribbonMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = WorldFxBounds,
            Visible = false,
        };
        _worldRoot.AddChild(_ribbonNode);
    }

    private static ArrayMesh BuildCrossedRibbonSegmentMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Color white = Colors.White;
        EmitQuad(
            st,
            new Vector3(-0.5f, 0.0f, -0.5f),
            new Vector3(0.5f, 0.0f, -0.5f),
            new Vector3(0.5f, 0.0f, 0.5f),
            new Vector3(-0.5f, 0.0f, 0.5f),
            Vector3.Up,
            white,
            uvAlongZ: true);
        EmitQuad(
            st,
            new Vector3(0.0f, -0.5f, -0.5f),
            new Vector3(0.0f, 0.5f, -0.5f),
            new Vector3(0.0f, 0.5f, 0.5f),
            new Vector3(0.0f, -0.5f, 0.5f),
            Vector3.Right,
            white,
            uvAlongZ: true);
        return st.Commit();
    }

    private static void EmitQuad(
        SurfaceTool st, Vector3 v0, Vector3 v1, Vector3 v2, Vector3 v3,
        Vector3 normal, Color col, bool uvAlongZ = false)
    {
        Vector2 uv0 = new(0.0f, 0.0f);
        Vector2 uv1 = new(0.0f, 1.0f);
        Vector2 uv2 = new(1.0f, 1.0f);
        Vector2 uv3 = new(1.0f, 0.0f);
        if (!uvAlongZ && col.R > 0.5f)
        {
            uv0 = new Vector2(0.0f, 0.0f);
            uv1 = new Vector2(1.0f, 0.0f);
            uv2 = new Vector2(1.0f, 1.0f);
            uv3 = new Vector2(0.0f, 1.0f);
        }

        void Emit(Vector3 v, Vector2 uv)
        {
            st.SetNormal(normal);
            st.SetColor(col);
            st.SetUV(uv);
            st.AddVertex(v);
        }

        Emit(v0, uv0);
        Emit(v1, uv1);
        Emit(v2, uv2);
        Emit(v0, uv0);
        Emit(v2, uv2);
        Emit(v3, uv3);
    }

    // -----------------------------------------------------------------------
    // Floating origin & sun sync
    // -----------------------------------------------------------------------

    private void SyncFloatingOrigin(Vec3 simPos, Vector3 renderOriginPos)
    {
        if (!_hasPrevPose)
        {
            _hasPrevPose = true;
            _prevSimPos = simPos;
            _prevRenderOriginPos = renderOriginPos;
            return;
        }

        Vector3 expectedDelta = SimBridge.ToGodot(simPos - _prevSimPos);
        Vector3 actualDelta = renderOriginPos - _prevRenderOriginPos;
        Vector3 shift = actualDelta - expectedDelta;
        _prevSimPos = simPos;
        _prevRenderOriginPos = renderOriginPos;

        if (shift.LengthSquared() < 1.0f)
        {
            return;
        }

        for (int i = 0; i < MaxCases; i++)
        {
            if (_cases[i].Active) _cases[i].Pos += shift;
        }
        for (int i = 0; i < MaxPlumes; i++)
        {
            if (_plumes[i].Active) _plumes[i].Pos += shift;
        }
        for (int i = 0; i < MaxSparks; i++)
        {
            if (_sparks[i].Active) _sparks[i].Pos += shift;
        }
        ShiftRing(_vortexLeft, shift);
        ShiftRing(_vortexRight, shift);
        ShiftRing(_contrail, shift);
        ShiftRing(_glycolStbd, shift);
        ShiftRing(_glycolPort, shift);
        ShiftRing(_oilSmoke, shift);
    }

    private static void ShiftRing(TrailSample[] ring, Vector3 shift)
    {
        for (int i = 0; i < ring.Length; i++)
        {
            if (ring[i].Valid) ring[i].Pos += shift;
        }
    }

    private void UpdateSunUniforms()
    {
        if (!_sunLookedUp)
        {
            _sunLookedUp = true;
            Node? parent = GetParent()?.GetParent();
            if (parent is not null)
            {
                foreach (Node child in parent.GetChildren())
                {
                    if (child is DirectionalLight3D light)
                    {
                        _sceneSun = light;
                        break;
                    }
                }
            }
        }

        if (_sceneSun is not null)
        {
            Vector3 sunDir = _sceneSun.GlobalTransform.Basis.Z.Normalized();
            _plumesMat.SetShaderParameter(SunDirParam, sunDir);
            _ribbonMat.SetShaderParameter(SunDirParam, sunDir);
        }
    }

    // -----------------------------------------------------------------------
    // 1. Guns: muzzle flashes, spent brass cases & steel links, cordite gun smoke
    // -----------------------------------------------------------------------

    private void UpdateWeapons(
        WeaponSystem weapons,
        Transform3D aircraftXform,
        Vector3 aircraftVelWorld,
        float dt)
    {
        int slots = Math.Min(weapons.SlotCount, 4);
        if (!_weaponTrackingInit)
        {
            for (int s = 0; s < slots; s++)
            {
                _lastSlotFired[s] = weapons.SlotFiredCount(s);
            }
            _weaponTrackingInit = true;
        }

        Basis airBasis = aircraftXform.Basis;

        for (int s = 0; s < slots; s++)
        {
            int firedNow = weapons.SlotFiredCount(s);
            int deltaShots = firedNow - _lastSlotFired[s];
            if (deltaShots < 0)
            {
                _lastSlotFired[s] = firedNow;
                continue;
            }
            if (deltaShots == 0)
            {
                continue;
            }

            _lastSlotFired[s] = firedNow;
            bool isCannon = s == 0 || s == 1;
            int visualIdx = s switch
            {
                0 => 0,
                1 => 1,
                2 => (firedNow & 1) == 0 ? 2 : 3,
                _ => (firedNow & 1) == 0 ? 4 : 5,
            };

            // Trigger muzzle flash on the fired barrel (slightly longer decay for daylight visibility).
            float dur = isCannon ? 0.068f : 0.050f;
            _muzzleTimer[visualIdx] = dur;
            _muzzleDuration[visualIdx] = dur;
            _muzzlePhase[visualIdx] = NextFloat();

            // Subtle pale cordite gun-muzzle smoke wisp.
            Vector3 muzzleWorld = aircraftXform * MuzzlePositions[visualIdx];
            Vector3 smokeVel = aircraftVelWorld * 0.84f
                + airBasis * new Vector3((NextFloat() - 0.5f) * 1.2f, (NextFloat() - 0.5f) * 0.8f, 2.5f);
            SpawnPlume(
                muzzleWorld,
                smokeVel,
                lifetime: isCannon ? 0.42f : 0.28f,
                startScale: isCannon ? 0.28f : 0.16f,
                endScale: isCannon ? 0.95f : 0.52f,
                kind: 2.0f,
                opacity: isCannon ? 0.65f : 0.40f);

            // Spent brass cartridge cases & disintegrating steel belt links from under-wing chutes.
            Vector3 chuteLocal = ToVec3(SpitfireCombatFxModel.GetEjectionChuteGodot(s));
            Vector3 chuteWorld = aircraftXform * chuteLocal;
            int spawnCount = Math.Min(deltaShots, 2);
            for (int c = 0; c < spawnCount; c++)
            {
                float sideSign = (s == 0 || s == 2) ? -1.0f : 1.0f;
                Vector3 ejectLocal = new(
                    sideSign * (0.3f + NextFloat() * 0.9f),
                    -(3.2f + NextFloat() * 2.2f),
                    1.2f + NextFloat() * 1.8f);
                // Cylindrical brass cartridge case (Y = cylinder height axis).
                Vector3 caseScale = isCannon
                    ? new Vector3(0.030f, 0.155f, 0.030f)
                    : new Vector3(0.020f, 0.105f, 0.020f);
                SpawnCase(
                    chuteWorld,
                    aircraftVelWorld * 0.95f + airBasis * ejectLocal,
                    caseScale,
                    new Color(0.96f, 0.76f, 0.28f),
                    lifetime: 1.25f);

                // Disintegrating parkerised steel belt link every shot on cannon, every other on MG.
                if (isCannon || ((firedNow + c) & 1) == 0)
                {
                    Vector3 linkLocal = new(
                        sideSign * (0.2f + NextFloat() * 1.1f),
                        -(2.8f + NextFloat() * 1.9f),
                        2.0f + NextFloat() * 2.2f);
                    Vector3 linkScale = isCannon
                        ? new Vector3(0.036f, 0.052f, 0.022f)
                        : new Vector3(0.024f, 0.036f, 0.016f);
                    SpawnCase(
                        chuteWorld,
                        aircraftVelWorld * 0.92f + airBasis * linkLocal,
                        linkScale,
                        new Color(0.22f, 0.23f, 0.26f),
                        lifetime: 1.05f);
                }
            }
        }

        int activeFlashes = 0;
        for (int i = 0; i < MuzzleNodeCount; i++)
        {
            if (_muzzleTimer[i] <= 0.0f) continue;
            _muzzleTimer[i] = MathF.Max(0.0f, _muzzleTimer[i] - dt);
            if (_muzzleTimer[i] <= 0.0f) continue;

            bool isCannon = i < 2;
            float norm = _muzzleTimer[i] / MathF.Max(0.01f, _muzzleDuration[i]);
            float intensity = MathF.Pow(norm, 0.45f);
            float len = isCannon ? (1.15f + 0.42f * norm) : (0.68f + 0.25f * norm);
            float rad = isCannon ? (0.95f + 0.30f * norm) : (0.56f + 0.18f * norm);

            Basis rot = Basis.FromEuler(new Vector3(0.0f, 0.0f, _muzzlePhase[i] * Mathf.Tau));
            Basis scale = Basis.FromScale(new Vector3(rad, rad, len));
            _muzzleMm.SetInstanceTransform(activeFlashes, new Transform3D(rot * scale, MuzzlePositions[i]));
            _muzzleMm.SetInstanceCustomData(activeFlashes, new Color(intensity, isCannon ? 0.0f : 1.0f, _muzzlePhase[i], 1.0f));
            activeFlashes++;
        }

        ActiveMuzzleFlashes = activeFlashes;
        _muzzleMm.VisibleInstanceCount = activeFlashes;
        _muzzleNode.Visible = activeFlashes > 0;
    }

    // -----------------------------------------------------------------------
    // 2. Hit sparks & continuous volumetric damage ribbons (glycol, oil) + fire
    // -----------------------------------------------------------------------

    private void UpdateHitSparks(
        DamageTarget? target,
        Transform3D aircraftXform,
        Vector3 aircraftVelWorld,
        float dt)
    {
        if (target is null) return;

        int total = target.HitPointTotal;
        if (total < _lastHitTotal)
        {
            _lastHitTotal = 0;
        }

        int newHits = Math.Min(total - _lastHitTotal, 4);
        if (newHits > 0)
        {
            for (int h = 0; h < newHits; h++)
            {
                int idx = (_lastHitTotal + h) % DamageTarget.MaxRecordedHitPoints;
                if (idx >= target.HitPointCount) continue;

                Vec3 localBody = target.HitPointBody(idx);
                var decal = SpitfireCombatFxModel.ProjectHitPointToAirframe(localBody.X, localBody.Y, localBody.Z);
                Vector3 hitWorld = aircraftXform * ToVec3(decal.PositionGodot);
                Vector3 nrmWorld = (aircraftXform.Basis * ToVec3(decal.NormalGodot)).Normalized();

                for (int s = 0; s < 6; s++)
                {
                    Vector3 scatter = new(
                        (NextFloat() - 0.5f) * 8.0f,
                        (NextFloat() - 0.5f) * 8.0f,
                        (NextFloat() - 0.5f) * 8.0f);
                    SpawnSpark(hitWorld, aircraftVelWorld * 0.75f + nrmWorld * (6.0f + NextFloat() * 8.0f) + scatter);
                }
            }
            _lastHitTotal = total;
        }
        _ = dt;
    }

    private void UpdateDamagePlumes(
        AircraftSimulator sim,
        Transform3D aircraftXform,
        Vector3 aircraftVelWorld,
        float dt)
    {
        DamageModel d = sim.Damage;
        var state = SpitfireCombatFxModel.ComputeDamagePlumes(
            d.EngineDamage,
            d.StructuralFraction,
            d.FuelDamage,
            d.Smoke,
            d.Fire,
            sim.CoolantC,
            d.EngineSeized);

        Basis airBasis = aircraftXform.Basis;

        // 1. Continuous white pressurized glycol vapour stream from underwing radiator exits.
        const float glycolLifetime = 1.65f;
        bool anyGlycolAlive = AgeRing(_glycolStbd, _glycolCount, dt / glycolLifetime, dt, buoyancyY: 1.15f, swayAmp: 0.65f);
        AgeRing(_glycolPort, _glycolCount, dt / glycolLifetime, dt, buoyancyY: 0.95f, swayAmp: 0.55f);
        if (!anyGlycolAlive && state.GlycolIntensity <= 0.02f)
        {
            _glycolCount = 0;
            _glycolHead = -1;
        }
        else
        {
            _glycolSampleAccum += dt;
            if (_glycolSampleAccum >= 0.022f)
            {
                _glycolSampleAccum = 0.0f;
                Vector3 stbdWorld = aircraftXform * ToVec3(SpitfireCombatFxModel.StarboardRadiatorExit);
                Vector3 portWorld = aircraftXform * ToVec3(SpitfireCombatFxModel.PortRadiatorExit);
                _glycolDistU += (float)(Math.Max(sim.Telemetry.SpeedMs, 25.0) * 0.022);
                _glycolHead = (_glycolHead + 1) % DamageRibbonSamples;
                _glycolStbd[_glycolHead] = new TrailSample
                {
                    Pos = stbdWorld,
                    Age = 0.0f,
                    Intensity = state.GlycolIntensity,
                    DistU = _glycolDistU,
                    Valid = true,
                };
                _glycolPort[_glycolHead] = new TrailSample
                {
                    Pos = portWorld,
                    Age = 0.0f,
                    Intensity = state.GlycolIntensity > 0.35f ? state.GlycolIntensity * 0.45f : 0.0f,
                    DistU = _glycolDistU + 7.3f,
                    Valid = true,
                };
                if (_glycolCount < DamageRibbonSamples) _glycolCount++;
            }
        }

        // 2. Continuous dark oil smoke stream from Merlin 66 engine cowling.
        const float oilLifetime = 2.10f;
        bool anyOilAlive = AgeRing(_oilSmoke, _oilCount, dt / oilLifetime, dt, buoyancyY: 1.55f, swayAmp: 0.80f);
        if (!anyOilAlive && state.OilSmokeIntensity <= 0.02f)
        {
            _oilCount = 0;
            _oilHead = -1;
        }
        else
        {
            _oilSampleAccum += dt;
            if (_oilSampleAccum >= 0.028f)
            {
                _oilSampleAccum = 0.0f;
                Vector3 oilWorld = aircraftXform * ToVec3(SpitfireCombatFxModel.EngineCowlSmokeOrigin);
                _oilDistU += (float)(Math.Max(sim.Telemetry.SpeedMs, 25.0) * 0.028);
                _oilHead = (_oilHead + 1) % DamageRibbonSamples;
                _oilSmoke[_oilHead] = new TrailSample
                {
                    Pos = oilWorld,
                    Age = 0.0f,
                    Intensity = state.OilSmokeIntensity,
                    DistU = _oilDistU,
                    Valid = true,
                };
                if (_oilCount < DamageRibbonSamples) _oilCount++;
            }
        }

        // 3. Engine cowling fire tongues from port/starboard Merlin exhaust bay.
        if (state.EngineFireIntensity > 0.02f)
        {
            float rate = Mathf.Lerp(18.0f, 36.0f, state.EngineFireIntensity);
            _fireAccum += dt * rate;
            int count = Math.Min((int)_fireAccum, 3);
            _fireAccum -= count;
            for (int i = 0; i < count; i++)
            {
                Vector3 originLocal = ToVec3((i & 1) == 0
                    ? SpitfireCombatFxModel.EngineFirePortOrigin
                    : SpitfireCombatFxModel.EngineFireStbdOrigin);
                originLocal += new Vector3((NextFloat() - 0.5f) * 0.16f, (NextFloat() - 0.5f) * 0.12f, (NextFloat() - 0.5f) * 0.30f);
                Vector3 worldPos = aircraftXform * originLocal;
                Vector3 puffVel = aircraftVelWorld * 0.78f
                    + airBasis * new Vector3((NextFloat() - 0.5f) * 1.2f, 0.35f + NextFloat() * 0.6f, 2.8f);
                SpawnPlume(
                    worldPos,
                    puffVel,
                    lifetime: 0.22f + NextFloat() * 0.12f,
                    startScale: 0.38f + 0.26f * state.EngineFireIntensity,
                    endScale: 1.05f + 0.65f * state.EngineFireIntensity,
                    kind: 3.0f,
                    opacity: 0.78f + 0.22f * state.EngineFireIntensity);
            }
        }
    }

    // -----------------------------------------------------------------------
    // 3. Wingtip vortices, high-altitude contrails, and humid prop-tip vapour
    // -----------------------------------------------------------------------

    private void UpdateCondensation(
        AircraftSimulator sim,
        Transform3D aircraftXform,
        double relativeHumidity,
        float dt)
    {
        var cond = SpitfireCombatFxModel.ComputeCondensation(
            sim.State.AltitudeMeters,
            sim.Telemetry.SpeedMs,
            sim.Telemetry.LoadFactorG,
            sim.EngineRpm,
            sim.EnginePowerWatts,
            sim.Telemetry.OnGround,
            relativeHumidity);

        LastPropTipVapour = cond.PropTipVapourIntensity;

        const float vortexLifetime = 1.40f;
        bool anyVortexAlive = AgeRing(_vortexLeft, _vortexCount, dt / vortexLifetime, dt, buoyancyY: 0.0f, swayAmp: 0.15f);
        AgeRing(_vortexRight, _vortexCount, dt / vortexLifetime, dt, buoyancyY: 0.0f, swayAmp: 0.15f);
        if (!anyVortexAlive && cond.WingtipVortexIntensity <= 0.005f)
        {
            _vortexCount = 0;
            _vortexHead = -1;
        }
        else
        {
            _vortexSampleAccum += dt;
            if (_vortexSampleAccum >= 0.020f)
            {
                _vortexSampleAccum = 0.0f;
                Vector3 lWorld = aircraftXform * ToVec3(SpitfireCombatFxModel.WingtipLeft);
                Vector3 rWorld = aircraftXform * ToVec3(SpitfireCombatFxModel.WingtipRight);
                _vortexDistU += (float)(sim.Telemetry.SpeedMs * 0.020);
                _vortexHead = (_vortexHead + 1) % VortexSamplesPerTip;
                _vortexLeft[_vortexHead] = new TrailSample
                {
                    Pos = lWorld,
                    Age = 0.0f,
                    Intensity = cond.WingtipVortexIntensity,
                    DistU = _vortexDistU,
                    Valid = true,
                };
                _vortexRight[_vortexHead] = new TrailSample
                {
                    Pos = rWorld,
                    Age = 0.0f,
                    Intensity = cond.WingtipVortexIntensity,
                    DistU = _vortexDistU,
                    Valid = true,
                };
                if (_vortexCount < VortexSamplesPerTip) _vortexCount++;
            }
        }

        float contrailIntensity = ContrailsEnabled ? cond.ContrailIntensity : 0.0f;
        const float contrailLifetime = 16.0f;
        bool anyContrailAlive = AgeRing(_contrail, _contrailCount, dt / contrailLifetime, dt, buoyancyY: 0.25f, swayAmp: 0.40f);
        if (!anyContrailAlive && contrailIntensity <= 0.005f)
        {
            _contrailCount = 0;
            _contrailHead = -1;
        }
        else if (contrailIntensity > 0.005f)
        {
            _contrailSampleAccum += dt;
            if (_contrailSampleAccum >= 0.075f)
            {
                _contrailSampleAccum = 0.0f;
                Vector3 cWorld = aircraftXform * ToVec3(SpitfireCombatFxModel.ContrailOrigin);
                _contrailDistU += (float)(sim.Telemetry.SpeedMs * 0.075);
                _contrailHead = (_contrailHead + 1) % ContrailSamples;
                _contrail[_contrailHead] = new TrailSample
                {
                    Pos = cWorld,
                    Age = 0.0f,
                    Intensity = contrailIntensity,
                    DistU = _contrailDistU,
                    Valid = true,
                };
                if (_contrailCount < ContrailSamples) _contrailCount++;
            }
        }
    }

    private static bool AgeRing(
        TrailSample[] ring, int count, float ageDelta, float dt, float buoyancyY, float swayAmp)
    {
        bool anyAlive = false;
        for (int i = 0; i < count; i++)
        {
            ring[i].Age += ageDelta;
            if (ring[i].Valid && ring[i].Age < 1.0f && ring[i].Intensity > 0.005f)
            {
                if (buoyancyY != 0.0f || swayAmp != 0.0f)
                {
                    float phase = ring[i].DistU * 0.35f;
                    ring[i].Pos.X += MathF.Sin(phase) * swayAmp * dt * ring[i].Age;
                    ring[i].Pos.Y += buoyancyY * dt * (0.25f + ring[i].Age);
                    ring[i].Pos.Z += MathF.Cos(phase * 1.13f) * swayAmp * dt * ring[i].Age;
                }
                anyAlive = true;
            }
        }
        return anyAlive;
    }

    private void UploadRibbons(Transform3D aircraftXform)
    {
        int segCount = 0;
        if (_vortexCount >= 2 && _vortexHead >= 0)
        {
            AppendLiveTip(_vortexLeft, _vortexHead, aircraftXform * ToVec3(SpitfireCombatFxModel.WingtipLeft),
                kind: 0.0f, startWidth: 0.055f, endWidth: 0.36f, ref segCount);
            AppendRibbon(_vortexLeft, _vortexHead, _vortexCount, VortexSamplesPerTip,
                kind: 0.0f, startWidth: 0.055f, endWidth: 0.36f, ref segCount);

            AppendLiveTip(_vortexRight, _vortexHead, aircraftXform * ToVec3(SpitfireCombatFxModel.WingtipRight),
                kind: 0.0f, startWidth: 0.055f, endWidth: 0.36f, ref segCount);
            AppendRibbon(_vortexRight, _vortexHead, _vortexCount, VortexSamplesPerTip,
                kind: 0.0f, startWidth: 0.055f, endWidth: 0.36f, ref segCount);
        }
        if (_contrailCount >= 2 && _contrailHead >= 0)
        {
            AppendLiveTip(_contrail, _contrailHead, aircraftXform * ToVec3(SpitfireCombatFxModel.ContrailOrigin),
                kind: 1.0f, startWidth: 0.52f, endWidth: 5.80f, ref segCount);
            AppendRibbon(_contrail, _contrailHead, _contrailCount, ContrailSamples,
                kind: 1.0f, startWidth: 0.52f, endWidth: 5.80f, ref segCount);
        }
        if (_glycolCount >= 2 && _glycolHead >= 0)
        {
            AppendLiveTip(_glycolStbd, _glycolHead, aircraftXform * ToVec3(SpitfireCombatFxModel.StarboardRadiatorExit),
                kind: 2.0f, startWidth: 0.36f, endWidth: 2.95f, ref segCount);
            AppendRibbon(_glycolStbd, _glycolHead, _glycolCount, DamageRibbonSamples,
                kind: 2.0f, startWidth: 0.36f, endWidth: 2.95f, ref segCount);

            AppendLiveTip(_glycolPort, _glycolHead, aircraftXform * ToVec3(SpitfireCombatFxModel.PortRadiatorExit),
                kind: 2.0f, startWidth: 0.22f, endWidth: 1.85f, ref segCount);
            AppendRibbon(_glycolPort, _glycolHead, _glycolCount, DamageRibbonSamples,
                kind: 2.0f, startWidth: 0.22f, endWidth: 1.85f, ref segCount);
        }
        if (_oilCount >= 2 && _oilHead >= 0)
        {
            AppendLiveTip(_oilSmoke, _oilHead, aircraftXform * ToVec3(SpitfireCombatFxModel.EngineCowlSmokeOrigin),
                kind: 3.0f, startWidth: 0.42f, endWidth: 3.60f, ref segCount);
            AppendRibbon(_oilSmoke, _oilHead, _oilCount, DamageRibbonSamples,
                kind: 3.0f, startWidth: 0.42f, endWidth: 3.60f, ref segCount);
        }

        ActiveRibbonSegments = segCount;
        _ribbonMm.VisibleInstanceCount = segCount;
        _ribbonNode.Visible = segCount > 0;
    }

    private void AppendLiveTip(
        TrailSample[] ring, int head, Vector3 livePos, float kind, float startWidth, float endWidth, ref int segCount)
    {
        if (segCount >= MaxRibbonSegments) return;
        TrailSample h = ring[head];
        if (!h.Valid || h.Intensity <= 0.005f || h.Age >= 0.95f) return;

        Vector3 d = h.Pos - livePos;
        float len = d.Length();
        if (len < 0.04f || len > 120.0f) return;

        Vector3 z = d / len;
        Vector3 helper = Mathf.Abs(z.Y) < 0.9f ? Vector3.Up : Vector3.Right;
        Vector3 x = z.Cross(helper).Normalized();
        Vector3 y = z.Cross(x);
        float midAge = h.Age * 0.5f;
        float width = Mathf.Lerp(startWidth, endWidth, MathF.Pow(midAge, 0.85f));
        Basis basis = new(x * width, y * width, z * len);
        _ribbonMm.SetInstanceTransform(segCount, new Transform3D(basis, 0.5f * (livePos + h.Pos)));
        _ribbonMm.SetInstanceCustomData(segCount, new Color(midAge, kind, h.Age, h.Intensity));
        segCount++;
    }

    private void AppendRibbon(
        TrailSample[] ring,
        int head,
        int count,
        int capacity,
        float kind,
        float startWidth,
        float endWidth,
        ref int segCount)
    {
        for (int k = 0; k < count - 1 && segCount < MaxRibbonSegments; k++)
        {
            int idxA = (head - k + capacity) % capacity;
            int idxB = (head - k - 1 + capacity) % capacity;
            TrailSample a = ring[idxA];
            TrailSample b = ring[idxB];
            if (!a.Valid || !b.Valid) continue;

            float intensity = MathF.Min(a.Intensity, b.Intensity);
            float age = 0.5f * (a.Age + b.Age);
            if (intensity <= 0.005f || age >= 1.0f) continue;

            Vector3 d = b.Pos - a.Pos;
            float len = d.Length();
            if (len < 0.05f || len > 120.0f) continue;

            Vector3 z = d / len;
            Vector3 helper = Mathf.Abs(z.Y) < 0.9f ? Vector3.Up : Vector3.Right;
            Vector3 x = z.Cross(helper).Normalized();
            Vector3 y = z.Cross(x);
            float width = Mathf.Lerp(startWidth, endWidth, MathF.Pow(age, 0.85f));
            Basis basis = new(x * width, y * width, z * len);
            _ribbonMm.SetInstanceTransform(segCount, new Transform3D(basis, 0.5f * (a.Pos + b.Pos)));
            _ribbonMm.SetInstanceCustomData(segCount, new Color(age, kind, MathF.Max(0.0f, b.Age - a.Age), intensity));
            segCount++;
        }
    }

    // -----------------------------------------------------------------------
    // Pool spawners & in-place GPU uploads (zero allocations)
    // -----------------------------------------------------------------------

    private void SpawnCase(Vector3 pos, Vector3 vel, Vector3 scale, Color tint, float lifetime)
    {
        int idx = _caseCursor;
        _caseCursor = (_caseCursor + 1) % MaxCases;
        _cases[idx] = new CaseParticle
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Euler = new Vector3(NextFloat() * Mathf.Tau, NextFloat() * Mathf.Tau, NextFloat() * Mathf.Tau),
            Spin = new Vector3((NextFloat() - 0.5f) * 28.0f, (NextFloat() - 0.5f) * 28.0f, (NextFloat() - 0.5f) * 28.0f),
            Age = 0.0f,
            Lifetime = lifetime,
            Scale = scale,
            Tint = tint,
        };
    }

    private void UploadCases(float dt)
    {
        int visible = 0;
        float drag = MathF.Exp(-3.2f * dt);
        for (int i = 0; i < MaxCases; i++)
        {
            if (!_cases[i].Active) continue;
            _cases[i].Age += dt;
            if (_cases[i].Age >= _cases[i].Lifetime)
            {
                _cases[i].Active = false;
                continue;
            }

            _cases[i].Vel *= drag;
            _cases[i].Vel.Y -= 9.81f * dt;
            _cases[i].Pos += _cases[i].Vel * dt;
            _cases[i].Euler += _cases[i].Spin * dt;

            Basis b = Basis.FromEuler(_cases[i].Euler).Scaled(_cases[i].Scale);
            _casesMm.SetInstanceTransform(visible, new Transform3D(b, _cases[i].Pos));
            _casesMm.SetInstanceColor(visible, _cases[i].Tint);
            visible++;
        }

        ActiveCases = visible;
        _casesMm.VisibleInstanceCount = visible;
        _casesNode.Visible = visible > 0;
    }

    private void SpawnPlume(
        Vector3 pos, Vector3 vel, float lifetime, float startScale, float endScale, float kind, float opacity)
    {
        int idx = _plumeCursor;
        _plumeCursor = (_plumeCursor + 1) % MaxPlumes;
        _plumes[idx] = new PlumeParticle
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Lifetime = lifetime,
            StartScale = startScale,
            EndScale = endScale,
            Kind = kind,
            Seed = NextFloat(),
            Opacity = opacity,
        };
    }

    private void UploadPlumes(float dt)
    {
        int visible = 0;
        float drag = MathF.Exp(-2.2f * dt);
        for (int i = 0; i < MaxPlumes; i++)
        {
            if (!_plumes[i].Active) continue;
            _plumes[i].Age += dt;
            if (_plumes[i].Age >= _plumes[i].Lifetime)
            {
                _plumes[i].Active = false;
                continue;
            }

            _plumes[i].Vel *= drag;
            _plumes[i].Pos += _plumes[i].Vel * dt;
            float normAge = _plumes[i].Age / _plumes[i].Lifetime;
            float scale = Mathf.Lerp(_plumes[i].StartScale, _plumes[i].EndScale, MathF.Sqrt(normAge));

            _plumesMm.SetInstanceTransform(visible, new Transform3D(Basis.FromScale(Vector3.One * scale), _plumes[i].Pos));
            _plumesMm.SetInstanceCustomData(visible, new Color(normAge, _plumes[i].Kind, _plumes[i].Seed, _plumes[i].Opacity));
            visible++;
        }

        ActivePlumes = visible;
        _plumesMm.VisibleInstanceCount = visible;
        _plumesNode.Visible = visible > 0;
    }

    private void SpawnSpark(Vector3 pos, Vector3 vel)
    {
        int idx = _sparkCursor;
        _sparkCursor = (_sparkCursor + 1) % MaxSparks;
        _sparks[idx] = new SparkParticle
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Lifetime = 0.14f + NextFloat() * 0.10f,
        };
    }

    private void UploadSparks(float dt)
    {
        int visible = 0;
        for (int i = 0; i < MaxSparks; i++)
        {
            if (!_sparks[i].Active) continue;
            _sparks[i].Age += dt;
            if (_sparks[i].Age >= _sparks[i].Lifetime)
            {
                _sparks[i].Active = false;
                continue;
            }

            _sparks[i].Vel.Y -= 9.81f * dt;
            _sparks[i].Pos += _sparks[i].Vel * dt;
            float fade = 1.0f - _sparks[i].Age / _sparks[i].Lifetime;
            Vector3 dir = _sparks[i].Vel.LengthSquared() > 0.01f ? _sparks[i].Vel.Normalized() : Vector3.Up;
            Vector3 helper = Mathf.Abs(dir.Y) < 0.9f ? Vector3.Up : Vector3.Right;
            Vector3 x = dir.Cross(helper).Normalized();
            Vector3 y = dir.Cross(x);
            Basis b = new(x * (0.025f * fade), y * (0.025f * fade), dir * (0.28f * fade));
            _sparksMm.SetInstanceTransform(visible, new Transform3D(b, _sparks[i].Pos));
            visible++;
        }

        _sparksMm.VisibleInstanceCount = visible;
        _sparksNode.Visible = visible > 0;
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
