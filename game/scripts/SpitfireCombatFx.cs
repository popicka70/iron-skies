using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Fleet-wide showcase combat, battle-damage, and atmospheric condensation effects
/// (Protected, ADR-0015). Opt-in per aircraft (<c>AircraftVisual.UsesShowcaseCombatFx</c>),
/// zero per-frame managed allocations, cached <see cref="StringName"/> uniforms &amp; shared
/// static meshes/shaders, and 0 draw calls when all effects are below threshold.
///
/// <para>Preserves <c>spitfire-mk9</c>'s exact measured MH434 anchors, C-wing gun ports,
/// and 1944 RAF belting verbatim while deriving wingtip vortices, 1–4 engine contrails,
/// humid piston prop-tip condensation rings, weapon muzzle flashes/chutes, hit sparks,
/// and damage plumes dynamically from each aircraft's real geometry and
/// <see cref="AircraftDefinition"/>.</para>
/// </summary>
public sealed partial class SpitfireCombatFx : Node3D
{
    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly Aabb WorldFxBounds = new(
        new Vector3(-50_000.0f, -50_000.0f, -50_000.0f),
        new Vector3(100_000.0f, 100_000.0f, 100_000.0f));

    // Note: never hold static strong references to Godot Resource/Mesh/Shader objects
    // (doing so prevents Godot's exit RefCounted teardown and triggers RID leak warnings).
    // ResourceLoader.Load<Shader> already caches shaders internally inside Godot.

    // Fixed-capacity pools (pre-allocated once in Build; zero per-frame heap allocations).
    private const int MaxMuzzleNodes = 8; // Supports up to 8-gun aircraft (P-47D, Mosquito FB VI) + Spitfire 6-port C-wing
    private const int MaxEngines = 4;
    private const int MaxCases = 180;
    private const int MaxPlumes = 96; // Near-source cordite wisps & engine cowling fire
    private const int MaxSparks = 48;
    private const int VortexSamplesPerTip = 72;
    private const int SingleEngineContrailSamples = 140;
    private const int MultiEngineContrailSamples = 120;
    private const int DamageRibbonSamples = 80;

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

    // Per-aircraft configuration resolved once in Build / first UpdateFrom.
    private string _aircraftId = "spitfire-mk9";
    private bool _isSpitfireMk9 = true;
    private bool _isJet;
    private bool _cockpitView;
    private FleetCombatFxModel.AirframeFxBounds _bounds;
    private bool _boundsResolvedFromModel;
    private bool _definitionInit;
    private float _vortexWidthScale = 1.0f;
    private float _contrailWidthScale = 1.0f;
    private float _damageWidthScale = 1.0f;

    private Vector3 _wingtipLeft = ToVec3(SpitfireCombatFxModel.WingtipLeft);
    private Vector3 _wingtipRight = ToVec3(SpitfireCombatFxModel.WingtipRight);
    private Vector3 _stbdRadiatorExit = ToVec3(SpitfireCombatFxModel.StarboardRadiatorExit);
    private Vector3 _portRadiatorExit = ToVec3(SpitfireCombatFxModel.PortRadiatorExit);
    private Vector3 _engineCowlSmokeOrigin = ToVec3(SpitfireCombatFxModel.EngineCowlSmokeOrigin);
    private Vector3 _engineFirePortOrigin = ToVec3(SpitfireCombatFxModel.EngineFirePortOrigin);
    private Vector3 _engineFireStbdOrigin = ToVec3(SpitfireCombatFxModel.EngineFireStbdOrigin);

    private int _engineCount = 1;
    private int _contrailCapacity = SingleEngineContrailSamples;
    private int _maxRibbonSegments;
    private readonly Vector3[] _propPositions = new Vector3[MaxEngines];
    private int _propCount;
    private float _propellerRadius;
    private readonly Vector3[] _contrailOrigins = new Vector3[MaxEngines];
    private readonly float[] _propVapourPhases = new float[MaxEngines];

    // Muzzle flash local state (attached to aircraft).
    private bool _hasForwardWeapons = true;
    private int _muzzleNodeCount = 6;
    private readonly Vector3[] _muzzlePositions = new Vector3[MaxMuzzleNodes];
    private readonly Vector3[] _chutePositions = new Vector3[MaxMuzzleNodes];
    private readonly bool[] _muzzleIsCannon = new bool[MaxMuzzleNodes];
    private readonly bool[] _muzzleIsHeavyCannon = new bool[MaxMuzzleNodes];
    private readonly float[] _muzzleCalibreMm = new float[MaxMuzzleNodes];
    private readonly float[] _muzzleTimer = new float[MaxMuzzleNodes];
    private readonly float[] _muzzleDuration = new float[MaxMuzzleNodes];
    private readonly float[] _muzzlePhase = new float[MaxMuzzleNodes];
    private readonly int[] _lastSlotFired = new int[MaxMuzzleNodes];
    private bool _weaponTrackingInit;
    private int _lastHitTotal;

    // Pooled non-shadow-casting dynamic OmniLight3D for muzzle flash & aircraft fire illumination.
    // Hidden (Visible = false) whenever idle so idle aircraft incur 0 shader light cost.
    private OmniLight3D? _combatLight;
    private bool _combatLightVisible;
    private double _fxTimeSec;
    private float _lastMuzzleFlashIntensity;
    private float _lastMuzzlePeakCalibreMm = 7.7f;
    private Vector3 _lastMuzzleCentroidLocal;
    private float _lastEngineFireIntensity;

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
    private bool _anyCasesActive;

    private MultiMeshInstance3D _plumesNode = null!;
    private MultiMesh _plumesMm = null!;
    private ShaderMaterial _plumesMat = null!;
    private readonly PlumeParticle[] _plumes = new PlumeParticle[MaxPlumes];
    private int _plumeCursor;
    private bool _anyPlumesActive;

    private MultiMeshInstance3D _sparksNode = null!;
    private MultiMesh _sparksMm = null!;
    private readonly SparkParticle[] _sparks = new SparkParticle[MaxSparks];
    private int _sparkCursor;
    private bool _anySparksActive;

    // Optional per-propeller humid condensation ring MultiMesh (piston aircraft other than spitfire-mk9).
    private MultiMeshInstance3D? _propVapourNode;
    private MultiMesh? _propVapourMm;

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

    private TrailSample[][] _contrails = Array.Empty<TrailSample[]>();
    private readonly int[] _contrailHead = new int[MaxEngines];
    private readonly int[] _contrailCount = new int[MaxEngines];
    private readonly float[] _contrailSampleAccum = new float[MaxEngines];
    private readonly float[] _contrailDistU = new float[MaxEngines];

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
    private Vector3 _lastSunDir = new(0.4f, 0.7f, 0.5f);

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
    public int ActivePropVapourRings { get; private set; }
    public bool CombatLightVisible => _combatLightVisible;
    public float CombatLightEnergy => _combatLightVisible && _combatLight is not null ? _combatLight.LightEnergy : 0.0f;

    private static readonly Vector3[] SpitfireMuzzlePositions =
    {
        ToVec3(SpitfireCombatFxModel.CannonMuzzleLeft),
        ToVec3(SpitfireCombatFxModel.CannonMuzzleRight),
        ToVec3(SpitfireCombatFxModel.MgInnerPortLeft),
        ToVec3(SpitfireCombatFxModel.MgOuterPortLeft),
        ToVec3(SpitfireCombatFxModel.MgInnerPortRight),
        ToVec3(SpitfireCombatFxModel.MgOuterPortRight),
    };

    private static Vector3 ToVec3(SpitfireCombatFxModel.Vec3F v) => new(v.X, v.Y, v.Z);
    private static SpitfireCombatFxModel.Vec3F ToVec3F(Vector3 v) => new(v.X, v.Y, v.Z);

    public void Build()
    {
        Build("spitfire-mk9", default, ReadOnlySpan<Vector3>.Empty, isJet: false, propellerRadius: 1.642f, hasModelBounds: false);
    }

    public void Build(
        string aircraftId,
        FleetCombatFxModel.AirframeFxBounds bounds,
        ReadOnlySpan<Vector3> propellerPositions,
        bool isJet,
        float propellerRadius = 0.0f,
        bool hasModelBounds = true)
    {
        Name = "SpitfireCombatFx";
        _aircraftId = string.IsNullOrEmpty(aircraftId) ? "spitfire-mk9" : aircraftId;
        _isSpitfireMk9 = string.Equals(_aircraftId, "spitfire-mk9", StringComparison.Ordinal);
        _isJet = isJet;
        _bounds = bounds;
        _boundsResolvedFromModel = hasModelBounds && bounds.WingtipX > 0.5f;
        _propellerRadius = propellerRadius;

        _propCount = Math.Min(propellerPositions.Length, MaxEngines);
        for (int i = 0; i < _propCount; i++)
        {
            _propPositions[i] = propellerPositions[i];
        }

        if (_isSpitfireMk9)
        {
            _engineCount = 1;
            _contrailCapacity = SingleEngineContrailSamples;
            _wingtipLeft = ToVec3(SpitfireCombatFxModel.WingtipLeft);
            _wingtipRight = ToVec3(SpitfireCombatFxModel.WingtipRight);
            _contrailOrigins[0] = ToVec3(SpitfireCombatFxModel.ContrailOrigin);
            _stbdRadiatorExit = ToVec3(SpitfireCombatFxModel.StarboardRadiatorExit);
            _portRadiatorExit = ToVec3(SpitfireCombatFxModel.PortRadiatorExit);
            _engineCowlSmokeOrigin = ToVec3(SpitfireCombatFxModel.EngineCowlSmokeOrigin);
            _engineFirePortOrigin = ToVec3(SpitfireCombatFxModel.EngineFirePortOrigin);
            _engineFireStbdOrigin = ToVec3(SpitfireCombatFxModel.EngineFireStbdOrigin);
            _muzzleNodeCount = SpitfireMuzzlePositions.Length;
            for (int i = 0; i < _muzzleNodeCount; i++)
            {
                _muzzlePositions[i] = SpitfireMuzzlePositions[i];
                _muzzleIsCannon[i] = i < 2;
                _muzzleIsHeavyCannon[i] = false;
                _muzzleCalibreMm[i] = i < 2 ? 20.0f : 12.7f;
            }
            _vortexWidthScale = 1.0f;
            _contrailWidthScale = 1.0f;
            _damageWidthScale = 1.0f;
        }
        else
        {
            _engineCount = Math.Clamp(_propCount > 0 ? _propCount : 1, 1, MaxEngines);
            _contrailCapacity = _engineCount == 1 ? SingleEngineContrailSamples : MultiEngineContrailSamples;
            if (_boundsResolvedFromModel)
            {
                ApplyAnchorsFromBounds(meanChordM: 2.4f);
            }
            else
            {
                _contrailOrigins[0] = new Vector3(0.0f, 0.25f, 5.0f);
            }
        }

        _contrails = new TrailSample[_engineCount][];
        for (int e = 0; e < _engineCount; e++)
        {
            _contrails[e] = new TrailSample[_contrailCapacity];
            _contrailHead[e] = -1;
            _contrailCount[e] = 0;
        }

        _maxRibbonSegments =
            (VortexSamplesPerTip - 1) * 2
            + (_contrailCapacity - 1) * _engineCount
            + (DamageRibbonSamples - 1) * 3
            + 6 + _engineCount;

        _worldRoot = new Node3D
        {
            Name = "SpitfireCombatFxWorld",
            TopLevel = true,
            GlobalTransform = Transform3D.Identity,
        };
        AddChild(_worldRoot);

        BuildMuzzleFlashes();
        BuildCombatLight();
        BuildSpentCases();
        BuildPlumes();
        BuildSparks();
        BuildRibbons();
        BuildPropTipVapourRings();
    }

    private void ApplyAnchorsFromBounds(float meanChordM)
    {
        float halfSpan = MathF.Max(3.5f, _bounds.WingtipX);
        _wingtipLeft = new Vector3(-halfSpan, _bounds.WingtipY, _bounds.WingtipZ);
        _wingtipRight = new Vector3(halfSpan, _bounds.WingtipY, _bounds.WingtipZ);
        _vortexWidthScale = Math.Clamp(halfSpan / 5.615f, 0.90f, 1.65f);
        _damageWidthScale = Math.Clamp(halfSpan / 5.615f, 0.95f, 1.75f);

        Span<SpitfireCombatFxModel.Vec3F> propSpan = stackalloc SpitfireCombatFxModel.Vec3F[MaxEngines];
        for (int e = 0; e < _propCount; e++)
        {
            propSpan[e] = ToVec3F(_propPositions[e]);
        }

        for (int e = 0; e < _engineCount; e++)
        {
            var prop = e < _propCount
                ? propSpan[e]
                : new SpitfireCombatFxModel.Vec3F(0.0f, _bounds.WingtipY, _bounds.MinZ + 0.5f);
            _contrailOrigins[e] = ToVec3(
                FleetCombatFxModel.ComputeContrailOriginGodot(prop, in _bounds, _isJet, meanChordM));
        }

        var dmg = FleetCombatFxModel.ComputeDamageOriginsGodot(propSpan[.._propCount], in _bounds, _isJet);
        _stbdRadiatorExit = ToVec3(dmg.StarboardRadiatorExit);
        _portRadiatorExit = ToVec3(dmg.PortRadiatorExit);
        _engineCowlSmokeOrigin = ToVec3(dmg.EngineCowlSmokeOrigin);
        _engineFirePortOrigin = ToVec3(dmg.EngineFirePortOrigin);
        _engineFireStbdOrigin = ToVec3(dmg.EngineFireStbdOrigin);
    }

    public void SetCockpitView(bool active)
    {
        _cockpitView = active;
    }

    public void ResetState()
    {
        Array.Clear(_muzzleTimer);
        Array.Clear(_cases);
        Array.Clear(_plumes);
        Array.Clear(_sparks);
        Array.Clear(_vortexLeft);
        Array.Clear(_vortexRight);
        for (int e = 0; e < _contrails.Length; e++)
        {
            Array.Clear(_contrails[e]);
            _contrailHead[e] = -1;
            _contrailCount[e] = 0;
            _contrailSampleAccum[e] = 0.0f;
            _contrailDistU[e] = 0.0f;
        }
        Array.Clear(_glycolStbd);
        Array.Clear(_glycolPort);
        Array.Clear(_oilSmoke);
        _vortexHead = -1;
        _vortexCount = 0;
        _glycolHead = -1;
        _glycolCount = 0;
        _oilHead = -1;
        _oilCount = 0;
        _weaponTrackingInit = false;
        _hasPrevPose = false;
        _lastHitTotal = 0;
        _anyCasesActive = false;
        _anyPlumesActive = false;
        _anySparksActive = false;
        LastPropTipVapour = 0.0f;
        ActiveMuzzleFlashes = 0;
        ActiveCases = 0;
        ActivePlumes = 0;
        ActiveRibbonSegments = 0;
        ActivePropVapourRings = 0;
        _fxTimeSec = 0.0;
        _lastMuzzleFlashIntensity = 0.0f;
        _lastMuzzlePeakCalibreMm = 7.7f;
        _lastMuzzleCentroidLocal = Vector3.Zero;
        _lastEngineFireIntensity = 0.0f;

        if (_muzzleNode is not null) _muzzleNode.Visible = false;
        if (_combatLight is not null)
        {
            _combatLight.Visible = false;
            _combatLight.LightEnergy = 0.0f;
        }
        _combatLightVisible = false;
        if (_casesNode is not null) _casesNode.Visible = false;
        if (_plumesNode is not null) _plumesNode.Visible = false;
        if (_sparksNode is not null) _sparksNode.Visible = false;
        if (_ribbonNode is not null) _ribbonNode.Visible = false;
        if (_propVapourNode is not null) _propVapourNode.Visible = false;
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

        if (!_definitionInit)
        {
            InitFromDefinition(sim);
        }

        float dt = (float)Math.Min(delta, 0.1);
        _fxTimeSec += dt;
        double rh = HumidityOverride >= 0.0 ? Math.Clamp(HumidityOverride, 0.0, 1.0) : relativeHumidity;

        SyncFloatingOrigin(sim.State.Position, aircraftGlobalTransform.Origin);
        UpdateSunUniforms();

        Vector3 aircraftVelWorld = SimBridge.ToGodot(sim.State.VelocityEnu);
        _lastMuzzleFlashIntensity = 0.0f;
        if (_hasForwardWeapons)
        {
            UpdateWeapons(sim.Weapons, aircraftGlobalTransform, aircraftVelWorld, dt);
        }
        if (target is not null)
        {
            UpdateHitSparks(target, aircraftGlobalTransform, aircraftVelWorld, dt);
        }
        UpdateDamagePlumes(sim, aircraftGlobalTransform, aircraftVelWorld, dt);
        UpdateCombatLight();
        UpdateCondensation(sim, aircraftGlobalTransform, rh, dt);
        UploadRibbons(aircraftGlobalTransform);
        UploadCases(dt);
        UploadPlumes(dt);
        UploadSparks(dt);
    }

    private void InitFromDefinition(AircraftSimulator sim)
    {
        _definitionInit = true;
        AircraftDefinition def = sim.Definition;

        if (!_isSpitfireMk9)
        {
            _contrailWidthScale = (float)FleetContrailModel.ComputeContrailWidthScale(def);
            if (!_boundsResolvedFromModel)
            {
                _bounds = FleetCombatFxModel.AirframeFxBounds.FromDimensions(
                    def.WingSpanM, def.MeanChordM, def.FuselageLengthM);
            }
            float meanChord = double.IsFinite(def.MeanChordM) && def.MeanChordM > 0.5
                ? (float)def.MeanChordM
                : 2.4f;
            ApplyAnchorsFromBounds(meanChord);

            // Configure forward pilot-fired weapons dynamically from AircraftDefinition.Weapons.
            int slotCount = Math.Min(sim.Weapons.SlotCount, MaxMuzzleNodes);
            _hasForwardWeapons = slotCount > 0;
            _muzzleNodeCount = slotCount;
            for (int s = 0; s < slotCount; s++)
            {
                WeaponDefinition w = sim.Weapons.SlotDefinition(s);
                Vec3 m = w.MuzzleOffsetBody;
                Vector3 muzzleGodot = new((float)m.Y, (float)-m.Z, (float)-m.X);
                _muzzlePositions[s] = muzzleGodot;
                _chutePositions[s] = ToVec3(FleetCombatFxModel.ComputeEjectionChuteGodot(ToVec3F(muzzleGodot)));
                _muzzleIsCannon[s] = double.IsFinite(w.ProjectileMassKg)
                    && w.ProjectileMassKg >= FleetCombatFxModel.CannonProjectileMassThresholdKg;
                _muzzleIsHeavyCannon[s] = double.IsFinite(w.ProjectileMassKg)
                    && w.ProjectileMassKg >= FleetCombatFxModel.HeavyCannonProjectileMassThresholdKg;
                _muzzleCalibreMm[s] = CombatLightingModel.InferCalibreMm(w.ProjectileMassKg);
            }
        }
        else
        {
            _hasForwardWeapons = sim.Weapons.SlotCount > 0;
        }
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
            InstanceCount = MaxMuzzleNodes,
            VisibleInstanceCount = 0,
            Mesh = BuildMuzzleFlashUnitMesh(),
        };
        _muzzleNode = new MultiMeshInstance3D
        {
            Name = "SpitfireMuzzleFlashes",
            Multimesh = _muzzleMm,
            MaterialOverride = mat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = new Aabb(new Vector3(-12f, -4f, -10f), new Vector3(24f, 8f, 20f)),
            Visible = false,
        };
        AddChild(_muzzleNode);
    }

    private void BuildCombatLight()
    {
        _combatLight = new OmniLight3D
        {
            Name = "AircraftCombatLight",
            LightColor = new Color(1.0f, 0.58f, 0.16f),
            LightEnergy = 0.0f,
            OmniRange = 14.0f,
            OmniAttenuation = 1.55f,
            ShadowEnabled = false,
            Visible = false,
        };
        AddChild(_combatLight);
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
        _plumesMat.SetShaderParameter(SunDirParam, _lastSunDir);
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
        _ribbonMat.SetShaderParameter(SunDirParam, _lastSunDir);
        _ribbonMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = _maxRibbonSegments,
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

    private void BuildPropTipVapourRings()
    {
        // Spitfire LF Mk IX renders humid prop-tip vapour directly inside spitfire_prop_blur.gdshader.
        // Turbojets (me262-a1a, ar234-b2) have no propellers and automatically skip vapour rings.
        if (_isSpitfireMk9 || _isJet || _propCount <= 0 || _propellerRadius <= 0.1f)
        {
            return;
        }

        var mat = new StandardMaterial3D
        {
            VertexColorUseAsAlbedo = true,
            AlbedoColor = Colors.White,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            DepthDrawMode = BaseMaterial3D.DepthDrawModeEnum.Disabled,
            RenderPriority = 2,
        };

        _propVapourMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            InstanceCount = _propCount,
            VisibleInstanceCount = 0,
            Mesh = BuildPropTipVapourRingMesh(),
        };
        _propVapourNode = new MultiMeshInstance3D
        {
            Name = "FleetPropTipVapour",
            Multimesh = _propVapourMm,
            MaterialOverride = mat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            CustomAabb = new Aabb(new Vector3(-12f, -4f, -8f), new Vector3(24f, 8f, 16f)),
            Visible = false,
        };
        AddChild(_propVapourNode);
    }

    private static ArrayMesh BuildPropTipVapourRingMesh()
    {
        // Feathered unit-radius annulus (inner 0.89 -> peak 0.955 -> outer 1.01) across two
        // slightly staggered XY planes for gentle depth from oblique angles.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        const int segments = 36;
        float[] zSlices = { -0.028f, 0.028f };
        float[] radii = { 0.895f, 0.955f, 1.010f };
        float[] alphas = { 0.0f, 1.0f, 0.0f };

        for (int s = 0; s < zSlices.Length; s++)
        {
            float z = zSlices[s];
            for (int band = 0; band < 2; band++)
            {
                float r0 = radii[band];
                float r1 = radii[band + 1];
                float a0 = alphas[band];
                float a1 = alphas[band + 1];

                for (int i = 0; i < segments; i++)
                {
                    float angA = i * Mathf.Tau / segments;
                    float angB = (i + 1) * Mathf.Tau / segments;
                    float swirlA = 0.78f + 0.22f * Mathf.Sin(angA * 3.0f + s * 1.7f);
                    float swirlB = 0.78f + 0.22f * Mathf.Sin(angB * 3.0f + s * 1.7f);

                    Vector3 p00 = new(Mathf.Cos(angA) * r0, Mathf.Sin(angA) * r0, z);
                    Vector3 p10 = new(Mathf.Cos(angB) * r0, Mathf.Sin(angB) * r0, z);
                    Vector3 p11 = new(Mathf.Cos(angB) * r1, Mathf.Sin(angB) * r1, z);
                    Vector3 p01 = new(Mathf.Cos(angA) * r1, Mathf.Sin(angA) * r1, z);

                    Color c00 = new(0.92f, 0.94f, 0.98f, a0 * swirlA);
                    Color c10 = new(0.92f, 0.94f, 0.98f, a0 * swirlB);
                    Color c11 = new(0.92f, 0.94f, 0.98f, a1 * swirlB);
                    Color c01 = new(0.92f, 0.94f, 0.98f, a1 * swirlA);

                    void Emit(Vector3 v, Color c)
                    {
                        st.SetNormal(Vector3.Forward);
                        st.SetColor(c);
                        st.AddVertex(v);
                    }

                    Emit(p00, c00);
                    Emit(p10, c10);
                    Emit(p11, c11);
                    Emit(p00, c00);
                    Emit(p11, c11);
                    Emit(p01, c01);
                }
            }
        }
        return st.Commit();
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

        if (_anyCasesActive)
        {
            for (int i = 0; i < MaxCases; i++)
            {
                if (_cases[i].Active) _cases[i].Pos += shift;
            }
        }
        if (_anyPlumesActive)
        {
            for (int i = 0; i < MaxPlumes; i++)
            {
                if (_plumes[i].Active) _plumes[i].Pos += shift;
            }
        }
        if (_anySparksActive)
        {
            for (int i = 0; i < MaxSparks; i++)
            {
                if (_sparks[i].Active) _sparks[i].Pos += shift;
            }
        }
        if (_vortexCount > 0)
        {
            ShiftRing(_vortexLeft, shift);
            ShiftRing(_vortexRight, shift);
        }
        for (int e = 0; e < _contrails.Length; e++)
        {
            if (_contrailCount[e] > 0) ShiftRing(_contrails[e], shift);
        }
        if (_glycolCount > 0)
        {
            ShiftRing(_glycolStbd, shift);
            ShiftRing(_glycolPort, shift);
        }
        if (_oilCount > 0)
        {
            ShiftRing(_oilSmoke, shift);
        }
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
            if (sunDir.DistanceSquaredTo(_lastSunDir) > 1e-6f)
            {
                _lastSunDir = sunDir;
                _plumesMat.SetShaderParameter(SunDirParam, sunDir);
                _ribbonMat.SetShaderParameter(SunDirParam, sunDir);
            }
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
        int slots = Math.Min(weapons.SlotCount, _isSpitfireMk9 ? 4 : MaxMuzzleNodes);
        if (slots == 0)
        {
            return;
        }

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
            int visualIdx;
            bool isCannon;
            bool isHeavy;
            Vector3 chuteLocal;
            float sideSign;

            if (_isSpitfireMk9)
            {
                isCannon = s == 0 || s == 1;
                isHeavy = false;
                visualIdx = s switch
                {
                    0 => 0,
                    1 => 1,
                    2 => (firedNow & 1) == 0 ? 2 : 3,
                    _ => (firedNow & 1) == 0 ? 4 : 5,
                };
                chuteLocal = ToVec3(SpitfireCombatFxModel.GetEjectionChuteGodot(s));
                sideSign = (s == 0 || s == 2) ? -1.0f : 1.0f;
            }
            else
            {
                visualIdx = s;
                isCannon = _muzzleIsCannon[s];
                isHeavy = _muzzleIsHeavyCannon[s];
                chuteLocal = _chutePositions[s];
                sideSign = _muzzlePositions[s].X < 0.0f ? -1.0f : 1.0f;
            }

            // Trigger muzzle flash on the fired barrel (slightly longer decay for daylight visibility).
            float dur = isHeavy ? 0.078f : isCannon ? 0.068f : 0.050f;
            _muzzleTimer[visualIdx] = dur;
            _muzzleDuration[visualIdx] = dur;
            _muzzlePhase[visualIdx] = NextFloat();

            // Subtle pale cordite gun-muzzle smoke wisp.
            Vector3 muzzleWorld = aircraftXform * _muzzlePositions[visualIdx];
            Vector3 smokeVel = aircraftVelWorld * 0.84f
                + airBasis * new Vector3((NextFloat() - 0.5f) * 1.2f, (NextFloat() - 0.5f) * 0.8f, 2.5f);
            SpawnPlume(
                muzzleWorld,
                smokeVel,
                lifetime: isHeavy ? 0.48f : isCannon ? 0.42f : 0.28f,
                startScale: isHeavy ? 0.36f : isCannon ? 0.28f : 0.16f,
                endScale: isHeavy ? 1.25f : isCannon ? 0.95f : 0.52f,
                kind: 2.0f,
                opacity: isCannon ? 0.65f : 0.40f);

            // Spent brass cartridge cases & disintegrating steel belt links from ejection chutes.
            Vector3 chuteWorld = aircraftXform * chuteLocal;
            int spawnCount = Math.Min(deltaShots, 2);
            for (int c = 0; c < spawnCount; c++)
            {
                Vector3 ejectLocal = new(
                    sideSign * (0.3f + NextFloat() * 0.9f),
                    -(3.2f + NextFloat() * 2.2f),
                    1.2f + NextFloat() * 1.8f);
                Vector3 caseScale = isCannon
                    ? new Vector3(0.030f, 0.155f, 0.030f)
                    : new Vector3(0.020f, 0.105f, 0.020f);
                SpawnCase(
                    chuteWorld,
                    aircraftVelWorld * 0.95f + airBasis * ejectLocal,
                    caseScale,
                    new Color(0.96f, 0.76f, 0.28f),
                    lifetime: 1.25f);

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
        float peakFlash = 0.0f;
        float peakCalibre = 7.7f;
        float weightSum = 0.0f;
        Vector3 centroidAccum = Vector3.Zero;
        for (int i = 0; i < _muzzleNodeCount; i++)
        {
            if (_muzzleTimer[i] <= 0.0f) continue;
            _muzzleTimer[i] = MathF.Max(0.0f, _muzzleTimer[i] - dt);
            if (_muzzleTimer[i] <= 0.0f) continue;

            bool isCannon = _muzzleIsCannon[i];
            bool isHeavy = _muzzleIsHeavyCannon[i];
            float norm = _muzzleTimer[i] / MathF.Max(0.01f, _muzzleDuration[i]);
            float intensity = MathF.Pow(norm, 0.45f);
            float heavyMul = isHeavy ? 1.22f : 1.0f;
            float len = (isCannon ? (1.15f + 0.42f * norm) : (0.68f + 0.25f * norm)) * heavyMul;
            float rad = (isCannon ? (0.95f + 0.30f * norm) : (0.56f + 0.18f * norm)) * heavyMul;

            Basis rot = Basis.FromEuler(new Vector3(0.0f, 0.0f, _muzzlePhase[i] * Mathf.Tau));
            Basis scale = Basis.FromScale(new Vector3(rad, rad, len));
            _muzzleMm.SetInstanceTransform(activeFlashes, new Transform3D(rot * scale, _muzzlePositions[i]));
            _muzzleMm.SetInstanceCustomData(activeFlashes, new Color(intensity, isCannon ? 0.0f : 1.0f, _muzzlePhase[i], 1.0f));
            activeFlashes++;

            float calibreMm = _muzzleCalibreMm[i] > 0.0f
                ? _muzzleCalibreMm[i]
                : (isHeavy ? 30.0f : isCannon ? 20.0f : 12.7f);
            float weight = intensity * (calibreMm * 0.05f);
            centroidAccum += _muzzlePositions[i] * weight;
            weightSum += weight;
            if (intensity > peakFlash) peakFlash = intensity;
            if (calibreMm > peakCalibre) peakCalibre = calibreMm;
        }

        if (activeFlashes > 0 && weightSum > 1e-4f)
        {
            _lastMuzzleFlashIntensity = MathF.Min(1.0f, peakFlash + 0.08f * (activeFlashes - 1));
            _lastMuzzlePeakCalibreMm = peakCalibre;
            Vector3 c = centroidAccum / weightSum;
            float liftY = MathF.Max(c.Y + 0.55f, 0.52f);
            _lastMuzzleCentroidLocal = new Vector3(c.X * 0.65f, liftY, c.Z + 0.35f);
        }
        else
        {
            _lastMuzzleFlashIntensity = 0.0f;
        }

        ActiveMuzzleFlashes = activeFlashes;
        if (activeFlashes > 0 || _muzzleNode.Visible)
        {
            _muzzleMm.VisibleInstanceCount = activeFlashes;
            _muzzleNode.Visible = activeFlashes > 0;
        }
    }

    // -----------------------------------------------------------------------
    // 2. Hit sparks & continuous volumetric damage ribbons (glycol, oil) + fire
    // -----------------------------------------------------------------------

    private void UpdateHitSparks(
        DamageTarget target,
        Transform3D aircraftXform,
        Vector3 aircraftVelWorld,
        float dt)
    {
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
                SpitfireCombatFxModel.SurfaceHitDecal decal = _isSpitfireMk9
                    ? SpitfireCombatFxModel.ProjectHitPointToAirframe(localBody.X, localBody.Y, localBody.Z)
                    : FleetCombatFxModel.ProjectHitPointToBounds(localBody.X, localBody.Y, localBody.Z, in _bounds);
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
        _lastEngineFireIntensity = 0.0f;
        if (_glycolCount == 0 && _oilCount == 0
            && d.EngineDamage <= 0.01 && d.StructuralFraction >= 0.99
            && d.Smoke <= 0.01 && d.Fire <= 0.01 && !d.EngineSeized
            && sim.CoolantC < 130.0)
        {
            return;
        }

        var state = SpitfireCombatFxModel.ComputeDamagePlumes(
            d.EngineDamage,
            d.StructuralFraction,
            d.FuelDamage,
            d.Smoke,
            d.Fire,
            sim.CoolantC,
            d.EngineSeized);
        _lastEngineFireIntensity = state.EngineFireIntensity;

        Basis airBasis = aircraftXform.Basis;

        // 1. Continuous white pressurized coolant/vapour stream from radiator/nacelle exits.
        const float glycolLifetime = 1.65f;
        bool anyGlycolAlive = _glycolCount > 0 && AgeRing(_glycolStbd, _glycolCount, dt / glycolLifetime, dt, buoyancyY: 1.15f, swayAmp: 0.65f);
        if (_glycolCount > 0)
        {
            AgeRing(_glycolPort, _glycolCount, dt / glycolLifetime, dt, buoyancyY: 0.95f, swayAmp: 0.55f);
        }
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
                Vector3 stbdWorld = aircraftXform * _stbdRadiatorExit;
                Vector3 portWorld = aircraftXform * _portRadiatorExit;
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

        // 2. Continuous dark oil smoke stream from engine cowling / nacelle.
        const float oilLifetime = 2.10f;
        bool anyOilAlive = _oilCount > 0 && AgeRing(_oilSmoke, _oilCount, dt / oilLifetime, dt, buoyancyY: 1.55f, swayAmp: 0.80f);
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
                Vector3 oilWorld = aircraftXform * _engineCowlSmokeOrigin;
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

        // 3. Engine cowling / nacelle fire tongues.
        if (state.EngineFireIntensity > 0.02f)
        {
            float rate = Mathf.Lerp(18.0f, 36.0f, state.EngineFireIntensity);
            _fireAccum += dt * rate;
            int count = Math.Min((int)_fireAccum, 3);
            _fireAccum -= count;
            for (int i = 0; i < count; i++)
            {
                Vector3 originLocal = (i & 1) == 0 ? _engineFirePortOrigin : _engineFireStbdOrigin;
                originLocal += new Vector3((NextFloat() - 0.5f) * 0.16f, (NextFloat() - 0.5f) * 0.12f, (NextFloat() - 0.5f) * 0.30f);
                Vector3 worldPos = aircraftXform * originLocal;
                Vector3 puffVel = aircraftVelWorld * 0.78f
                    + airBasis * new Vector3((NextFloat() - 0.5f) * 1.2f, 0.35f + NextFloat() * 0.6f, 2.8f);
                SpawnPlume(
                    worldPos,
                    puffVel,
                    lifetime: 0.22f + NextFloat() * 0.12f,
                    startScale: (0.38f + 0.26f * state.EngineFireIntensity) * _damageWidthScale,
                    endScale: (1.05f + 0.65f * state.EngineFireIntensity) * _damageWidthScale,
                    kind: 3.0f,
                    opacity: 0.78f + 0.22f * state.EngineFireIntensity);
            }
        }
    }

    private void UpdateCombatLight()
    {
        if (_combatLight is null)
        {
            return;
        }

        bool hasMuzzle = _lastMuzzleFlashIntensity > 0.01f;
        bool hasFire = _lastEngineFireIntensity > 0.01f;
        if (!hasMuzzle && !hasFire)
        {
            if (_combatLightVisible)
            {
                _combatLight.Visible = false;
                _combatLight.LightEnergy = 0.0f;
                _combatLightVisible = false;
            }
            return;
        }

        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        CombatLightingModel.CombatLightSample muzzleSample = hasMuzzle
            ? CombatLightingModel.ComputeMuzzleFlashLight(
                sunElev, _lastMuzzlePeakCalibreMm, _lastMuzzleFlashIntensity, _fxTimeSec)
            : CombatLightingModel.CombatLightSample.Off;
        CombatLightingModel.CombatLightSample fireSample = hasFire
            ? CombatLightingModel.ComputeAircraftFireLight(
                sunElev, _lastEngineFireIntensity, _fxTimeSec)
            : CombatLightingModel.CombatLightSample.Off;

        CombatLightingModel.CombatLightSample chosen;
        Vector3 pos;
        if (muzzleSample.Active && fireSample.Active)
        {
            float sumE = muzzleSample.Energy + fireSample.Energy;
            float wM = muzzleSample.Energy / MathF.Max(1e-4f, sumE);
            Vector3 firePos = 0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin);
            firePos.Y += 0.45f;
            pos = _lastMuzzleCentroidLocal * wM + firePos * (1.0f - wM);
            chosen = new CombatLightingModel.CombatLightSample(
                Energy: MathF.Min(14.0f, sumE),
                RangeM: MathF.Max(muzzleSample.RangeM, fireSample.RangeM),
                R: muzzleSample.R * wM + fireSample.R * (1.0f - wM),
                G: muzzleSample.G * wM + fireSample.G * (1.0f - wM),
                B: muzzleSample.B * wM + fireSample.B * (1.0f - wM),
                Active: true);
        }
        else if (muzzleSample.Active)
        {
            chosen = muzzleSample;
            pos = _lastMuzzleCentroidLocal;
        }
        else if (fireSample.Active)
        {
            chosen = fireSample;
            pos = 0.5f * (_engineFirePortOrigin + _engineFireStbdOrigin);
            pos.Y += 0.45f;
        }
        else
        {
            if (_combatLightVisible)
            {
                _combatLight.Visible = false;
                _combatLight.LightEnergy = 0.0f;
                _combatLightVisible = false;
            }
            return;
        }

        _combatLight.Position = pos;
        _combatLight.LightColor = new Color(chosen.R, chosen.G, chosen.B);
        _combatLight.LightEnergy = chosen.Energy;
        _combatLight.OmniRange = chosen.RangeM;
        if (!_combatLightVisible)
        {
            _combatLight.Visible = true;
            _combatLightVisible = true;
        }
    }

    // -----------------------------------------------------------------------
    // 3. Wingtip vortices, 1–4 engine contrails, and humid prop-tip vapour
    // -----------------------------------------------------------------------

    private void UpdateCondensation(
        AircraftSimulator sim,
        Transform3D aircraftXform,
        double relativeHumidity,
        float dt)
    {
        float vortexIntensity;
        Span<float> engineContrailIntensity = stackalloc float[MaxEngines];

        if (_isSpitfireMk9)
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
            vortexIntensity = cond.WingtipVortexIntensity;
            engineContrailIntensity[0] = ContrailsEnabled ? cond.ContrailIntensity : 0.0f;
        }
        else
        {
            int simEngines = Math.Clamp(sim.EngineCount, 1, MaxEngines);
            Span<double> rpms = stackalloc double[MaxEngines];
            Span<double> powers = stackalloc double[MaxEngines];
            Span<bool> inactive = stackalloc bool[MaxEngines];
            for (int e = 0; e < simEngines; e++)
            {
                rpms[e] = sim.EngineRpmAt(e);
                powers[e] = sim.EnginePowerWattsAt(e);
                inactive[e] = sim.EngineFailedAt(e) || sim.EngineFeatheredAt(e) || sim.EngineFlamedOutAt(e);
            }

            Quat q = sim.State.Orientation;
            Vec3 right = q.Rotate(Vec3.UnitY);
            Vec3 up = -q.Rotate(Vec3.UnitZ);
            double bankRad = DeterministicMath.Atan2(right.Z, up.Z);
            double tempK = FleetContrailModel.ResolveAmbientTemperatureK(sim.State.AltitudeMeters);

            var input = new FleetCondensationInput(
                AltitudeMeters: sim.State.AltitudeMeters,
                SpeedMs: sim.Telemetry.SpeedMs,
                LoadFactorG: sim.Telemetry.LoadFactorG,
                DynamicPressurePa: sim.Telemetry.DynamicPressurePa,
                MassKg: sim.State.MassKg,
                BankAngleRad: bankRad,
                OnGround: sim.Telemetry.OnGround,
                RelativeHumidity: relativeHumidity,
                AmbientTemperatureK: tempK);

            FleetContrailState state = FleetContrailModel.Evaluate(
                sim.Definition, in input, rpms[..simEngines], powers[..simEngines], inactive[..simEngines]);

            vortexIntensity = (float)state.WingtipVortexIntensity;
            for (int e = 0; e < _engineCount; e++)
            {
                int src = e < simEngines ? e : 0;
                engineContrailIntensity[e] = ContrailsEnabled ? (float)state.GetEngineIntensity(src) : 0.0f;
            }

            UpdateFleetPropTipVapour(sim, rpms, inactive, relativeHumidity, dt);
        }

        // Wingtip vortices (left + right).
        const float vortexLifetime = 1.40f;
        bool anyVortexAlive = _vortexCount > 0 && AgeRing(_vortexLeft, _vortexCount, dt / vortexLifetime, dt, buoyancyY: 0.0f, swayAmp: 0.15f);
        if (_vortexCount > 0)
        {
            AgeRing(_vortexRight, _vortexCount, dt / vortexLifetime, dt, buoyancyY: 0.0f, swayAmp: 0.15f);
        }
        if (!anyVortexAlive && vortexIntensity <= 0.005f)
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
                Vector3 lWorld = aircraftXform * _wingtipLeft;
                Vector3 rWorld = aircraftXform * _wingtipRight;
                _vortexDistU += (float)(sim.Telemetry.SpeedMs * 0.020);
                _vortexHead = (_vortexHead + 1) % VortexSamplesPerTip;
                _vortexLeft[_vortexHead] = new TrailSample
                {
                    Pos = lWorld,
                    Age = 0.0f,
                    Intensity = vortexIntensity,
                    DistU = _vortexDistU,
                    Valid = true,
                };
                _vortexRight[_vortexHead] = new TrailSample
                {
                    Pos = rWorld,
                    Age = 0.0f,
                    Intensity = vortexIntensity,
                    DistU = _vortexDistU,
                    Valid = true,
                };
                if (_vortexCount < VortexSamplesPerTip) _vortexCount++;
            }
        }

        // Per-engine high-altitude contrails (1, 2, 3, or 4 engines).
        const float contrailLifetime = 16.0f;
        float sampleInterval = _engineCount == 1 ? 0.075f : 0.095f;
        for (int e = 0; e < _engineCount; e++)
        {
            float cIntensity = engineContrailIntensity[e];
            TrailSample[] ring = _contrails[e];
            int count = _contrailCount[e];
            bool anyAlive = count > 0 && AgeRing(ring, count, dt / contrailLifetime, dt, buoyancyY: 0.25f, swayAmp: 0.40f);
            if (!anyAlive && cIntensity <= 0.005f)
            {
                _contrailCount[e] = 0;
                _contrailHead[e] = -1;
            }
            else if (cIntensity > 0.005f)
            {
                _contrailSampleAccum[e] += dt;
                if (_contrailSampleAccum[e] >= sampleInterval)
                {
                    _contrailSampleAccum[e] = 0.0f;
                    Vector3 cWorld = aircraftXform * _contrailOrigins[e];
                    _contrailDistU[e] += (float)(sim.Telemetry.SpeedMs * sampleInterval);
                    int head = (_contrailHead[e] + 1) % _contrailCapacity;
                    _contrailHead[e] = head;
                    ring[head] = new TrailSample
                    {
                        Pos = cWorld,
                        Age = 0.0f,
                        Intensity = cIntensity,
                        DistU = _contrailDistU[e] + e * 11.3f,
                        Valid = true,
                    };
                    if (_contrailCount[e] < _contrailCapacity) _contrailCount[e]++;
                }
            }
        }
    }

    private void UpdateFleetPropTipVapour(
        AircraftSimulator sim,
        ReadOnlySpan<double> rpms,
        ReadOnlySpan<bool> inactive,
        double relativeHumidity,
        float dt)
    {
        if (_isJet || _propVapourNode is null || _propVapourMm is null)
        {
            LastPropTipVapour = 0.0f;
            ActivePropVapourRings = 0;
            return;
        }

        // Fast-path skip when dry, high-altitude, or fast cruise.
        if (relativeHumidity < 0.78 || sim.State.AltitudeMeters >= 2500.0 || sim.Telemetry.SpeedMs >= 95.0)
        {
            LastPropTipVapour = 0.0f;
            ActivePropVapourRings = 0;
            if (_propVapourNode.Visible)
            {
                _propVapourMm.VisibleInstanceCount = 0;
                _propVapourNode.Visible = false;
            }
            return;
        }

        EngineDefinition[] engDefs = sim.Definition.Engines;
        float maxVapour = 0.0f;
        int visible = 0;
        float cockpitAtten = _cockpitView ? 0.22f : 1.0f;

        for (int i = 0; i < _propCount; i++)
        {
            int engIdx = i < sim.EngineCount ? i : 0;
            double maxRpm = engIdx < engDefs.Length ? engDefs[engIdx].MaxRpm : sim.Definition.MaxRpm;
            float vap = FleetCombatFxModel.ComputePropTipVapourIntensity(
                sim.State.AltitudeMeters,
                sim.Telemetry.SpeedMs,
                rpms[engIdx],
                maxRpm,
                isJet: false,
                engineInactive: inactive[engIdx],
                relativeHumidity: relativeHumidity);

            if (vap > maxVapour) maxVapour = vap;
            if (vap <= 0.002f) continue;

            _propVapourPhases[i] = (_propVapourPhases[i] + (float)(rpms[engIdx] / 60.0) * 0.35f * dt) % Mathf.Tau;
            Basis rot = Basis.FromEuler(new Vector3(0.0f, 0.0f, _propVapourPhases[i]));
            Basis scale = Basis.FromScale(new Vector3(_propellerRadius, _propellerRadius, 1.0f));
            _propVapourMm.SetInstanceTransform(visible, new Transform3D(rot * scale, _propPositions[i]));
            _propVapourMm.SetInstanceColor(visible, new Color(0.95f, 0.97f, 1.0f, vap * 0.26f * cockpitAtten));
            visible++;
        }

        LastPropTipVapour = maxVapour;
        ActivePropVapourRings = visible;
        if (visible > 0 || _propVapourNode.Visible)
        {
            _propVapourMm.VisibleInstanceCount = visible;
            _propVapourNode.Visible = visible > 0;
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
            float vStart = 0.055f * _vortexWidthScale;
            float vEnd = 0.36f * _vortexWidthScale;
            AppendLiveTip(_vortexLeft, _vortexHead, aircraftXform * _wingtipLeft,
                kind: 0.0f, startWidth: vStart, endWidth: vEnd, ref segCount);
            AppendRibbon(_vortexLeft, _vortexHead, _vortexCount, VortexSamplesPerTip,
                kind: 0.0f, startWidth: vStart, endWidth: vEnd, ref segCount);

            AppendLiveTip(_vortexRight, _vortexHead, aircraftXform * _wingtipRight,
                kind: 0.0f, startWidth: vStart, endWidth: vEnd, ref segCount);
            AppendRibbon(_vortexRight, _vortexHead, _vortexCount, VortexSamplesPerTip,
                kind: 0.0f, startWidth: vStart, endWidth: vEnd, ref segCount);
        }

        float cStart = 0.52f * _contrailWidthScale;
        float cEnd = 5.80f * _contrailWidthScale;
        for (int e = 0; e < _engineCount; e++)
        {
            if (_contrailCount[e] >= 2 && _contrailHead[e] >= 0)
            {
                TrailSample[] ring = _contrails[e];
                AppendLiveTip(ring, _contrailHead[e], aircraftXform * _contrailOrigins[e],
                    kind: 1.0f, startWidth: cStart, endWidth: cEnd, ref segCount);
                AppendRibbon(ring, _contrailHead[e], _contrailCount[e], _contrailCapacity,
                    kind: 1.0f, startWidth: cStart, endWidth: cEnd, ref segCount);
            }
        }

        if (_glycolCount >= 2 && _glycolHead >= 0)
        {
            AppendLiveTip(_glycolStbd, _glycolHead, aircraftXform * _stbdRadiatorExit,
                kind: 2.0f, startWidth: 0.36f * _damageWidthScale, endWidth: 2.95f * _damageWidthScale, ref segCount);
            AppendRibbon(_glycolStbd, _glycolHead, _glycolCount, DamageRibbonSamples,
                kind: 2.0f, startWidth: 0.36f * _damageWidthScale, endWidth: 2.95f * _damageWidthScale, ref segCount);

            AppendLiveTip(_glycolPort, _glycolHead, aircraftXform * _portRadiatorExit,
                kind: 2.0f, startWidth: 0.22f * _damageWidthScale, endWidth: 1.85f * _damageWidthScale, ref segCount);
            AppendRibbon(_glycolPort, _glycolHead, _glycolCount, DamageRibbonSamples,
                kind: 2.0f, startWidth: 0.22f * _damageWidthScale, endWidth: 1.85f * _damageWidthScale, ref segCount);
        }
        if (_oilCount >= 2 && _oilHead >= 0)
        {
            AppendLiveTip(_oilSmoke, _oilHead, aircraftXform * _engineCowlSmokeOrigin,
                kind: 3.0f, startWidth: 0.42f * _damageWidthScale, endWidth: 3.60f * _damageWidthScale, ref segCount);
            AppendRibbon(_oilSmoke, _oilHead, _oilCount, DamageRibbonSamples,
                kind: 3.0f, startWidth: 0.42f * _damageWidthScale, endWidth: 3.60f * _damageWidthScale, ref segCount);
        }

        ActiveRibbonSegments = segCount;
        if (segCount > 0 || _ribbonNode.Visible)
        {
            _ribbonMm.VisibleInstanceCount = segCount;
            _ribbonNode.Visible = segCount > 0;
        }
    }

    private void AppendLiveTip(
        TrailSample[] ring, int head, Vector3 livePos, float kind, float startWidth, float endWidth, ref int segCount)
    {
        if (segCount >= _maxRibbonSegments) return;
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
        for (int k = 0; k < count - 1 && segCount < _maxRibbonSegments; k++)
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
    // Pool spawners & in-place GPU uploads (zero allocations, O(1) idle skip)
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
        _anyCasesActive = true;
    }

    private void UploadCases(float dt)
    {
        if (!_anyCasesActive)
        {
            return;
        }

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

        _anyCasesActive = visible > 0;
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
        _anyPlumesActive = true;
    }

    private void UploadPlumes(float dt)
    {
        if (!_anyPlumesActive)
        {
            return;
        }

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

        _anyPlumesActive = visible > 0;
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
        _anySparksActive = true;
    }

    private void UploadSparks(float dt)
    {
        if (!_anySparksActive)
        {
            return;
        }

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

        _anySparksActive = visible > 0;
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
