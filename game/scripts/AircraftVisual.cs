using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Data-driven aircraft presentation. Loads a glTF model from
/// <c>res://assets/aircraft/&lt;id&gt;/model/&lt;id&gt;_lod0.glb</c> and drives the
/// contract nodes (propeller, flaps, gear, canopy, cockpit interior). Falls back to
/// the original primitive visuals when an asset is missing, so CI and the demo never
/// break.
/// </summary>
public sealed partial class AircraftVisual : Node3D
{
    private Node3D? _model;
    private SpitfireVisual? _fallbackPlane;
    private BomberVisual? _fallbackBomber;
    private string _aircraftId = "";
    private bool _isJet;
    private bool _useShowcasePropBlur;

    // Turbojet types: their PropellerL/R contract nodes are static compressor
    // faces, not propellers, so no translucent propeller disc is built.
    private static readonly HashSet<string> JetAircraft = new(StringComparer.Ordinal)
    {
        "ar234-b2",
        "ho229-v3",
        "me262-a1a",
    };

    private static readonly HashSet<string> RocketAircraft = new(StringComparer.Ordinal)
    {
        "me163-b1a",
    };

    // Fleet-wide layered motion-blur propeller disc shader across all 24 propeller aircraft.
    // Turbojets (ar234-b2, me262-a1a) keep static axial compressor faces untouched.
    private static readonly HashSet<string> ShowcasePropBlurAircraft = new(StringComparer.Ordinal)
    {
        "a20g", "a6m2", "a6m5", "b17g", "b24j", "b25j", "b26b", "d3a1", "g4m1",
        "bf109-f2", "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "he177", "hs129", "hurricane-mk2b", "il2m3", "il4", "ju52-3m", "ju87d", "ju88-a4", "ki43", "la5fn", "la7", "lancaster-b1",
        "mosquito-fb6", "p38j", "p39q", "p47b", "p47d-25", "p51d-25", "pe2", "po2", "spitfire-mk14", "spitfire-mk2a", "spitfire-mk9",
        "tempest-v", "tu2", "typhoon-1b", "wellington-bx", "yak1", "yak3", "yak9", "i16", "cr42", "mc202", "sm79",
        "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel",
    };

    public static bool UsesShowcasePropBlur(string aircraftId) =>
        ShowcasePropBlurAircraft.Contains(aircraftId);

    // Per-aircraft opt-in for the exterior seated pilot mesh (LOD0 + LOD1, dropped at LOD2,
    // hidden in cockpit view). All other 34 shipped aircraft carry embedded exterior pilots.
    private static readonly HashSet<string> ShowcasePilotAircraft = new(StringComparer.Ordinal)
    {
        "a6m2", "a6m5", "albatros-dva",
        "bf109-f2", "bf109-g6", "bf109-k4",
        "cr42", "d3a1", "g4m1",
        "fokker-dr1", "fw190-a8", "fw190-d9",
        "he177", "hs129", "il4", "ju87d", "ki43",
        "mc202", "me262-a1a", "nieuport-17", "po2",
        "sm79", "sopwith-camel", "sopwith-triplane", "spitfire-mk9",
        "tu2", "wellington-bx",
    };

    public static bool UsesShowcasePilot(string aircraftId) =>
        ShowcasePilotAircraft.Contains(aircraftId);

    // Fleet-wide exhaust heat shimmer, dusk/night combustion flame tongues (or axial
    // turbine glow on jets), and engine-start cough smoke / spool haze across all 26 aircraft.
    // Preserves spitfire-mk9 Merlin 66 behavior 100% bit-identically.
    private static readonly HashSet<string> ShowcaseExhaustAircraft = new(StringComparer.Ordinal)
    {
        "a20g", "a6m2", "a6m5", "ar234-b2", "b17g", "b24j", "b25j", "b26b", "d3a1", "g4m1",
        "bf109-f2", "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "he177", "hs129", "hurricane-mk2b", "il2m3", "il4", "ju52-3m", "ju87d", "ju88-a4", "ki43", "la5fn", "la7", "lancaster-b1", "me262-a1a",
        "mosquito-fb6", "p38j", "p39q", "p47b", "p47d-25", "p51d-25", "pe2", "po2", "spitfire-mk14", "spitfire-mk2a", "spitfire-mk9",
        "tempest-v", "tu2", "typhoon-1b", "wellington-bx", "ho229-v3", "me163-b1a", "yak1", "yak3", "yak9", "i16", "cr42", "mc202", "sm79",
        "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel",
    };

    // Fleet-wide pilot-eye and panel life (engine-RPM vibration calibrated per airframe
    // class + G-induced head inertia across all 26 hero cockpits).
    private static readonly HashSet<string> ShowcaseCockpitLifeAircraft = new(StringComparer.Ordinal)
    {
        "a20g", "a6m2", "a6m5", "ar234-b2", "b17g", "b24j", "b25j", "b26b", "d3a1", "g4m1",
        "bf109-f2", "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "he177", "hs129", "hurricane-mk2b", "il2m3", "il4", "ju52-3m", "ju87d", "ju88-a4", "ki43", "la5fn", "la7", "lancaster-b1", "me262-a1a",
        "mosquito-fb6", "p38j", "p39q", "p47b", "p47d-25", "p51d-25", "pe2", "po2", "spitfire-mk14", "spitfire-mk2a", "spitfire-mk9",
        "tempest-v", "tu2", "typhoon-1b", "wellington-bx", "ho229-v3", "me163-b1a", "yak1", "yak3", "yak9", "i16", "cr42", "mc202", "sm79",
        "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel",
    };

    public static bool UsesShowcaseCockpitLife(string aircraftId) =>
        ShowcaseCockpitLifeAircraft.Contains(aircraftId);

    public static bool UsesShowcaseExhaust(string aircraftId) =>
        ShowcaseExhaustAircraft.Contains(aircraftId);

    // Per-aircraft opt-in for Spitfire showcase living exterior (hinge-accurate control
    // surfaces, 85 deg split flaps, outward-up hydraulic main gear with fixed Mk IX tailwheel,
    // sliding canopy hood, and automatic/ground twin radiator flaps across LOD0/1/2).
    // Leaves all other aircraft completely unchanged.
    private static readonly HashSet<string> ShowcaseExteriorAircraft = new(StringComparer.Ordinal)
    {
        "spitfire-mk9",
    };

    public static bool UsesShowcaseExterior(string aircraftId) =>
        ShowcaseExteriorAircraft.Contains(aircraftId);

    public static bool UsesFleetLivingExterior(string aircraftId) =>
        FleetExteriorKinematicsModel.UsesFleetLivingExterior(aircraftId);

    // Fleet-wide showcase combat, battle-damage, and atmospheric condensation effects
    // (data-driven gun flashes/chutes/belting, hit-point decals/sparks, coolant/oil/fire
    // damage plumes, real-span wingtip vortices, 1-4 engine contrails, and piston humid
    // prop-tip condensation rings across all 26 aircraft).
    private static readonly HashSet<string> ShowcaseCombatFxAircraft = new(StringComparer.Ordinal)
    {
        "a20g", "a6m2", "a6m5", "ar234-b2", "b17g", "b24j", "b25j", "b26b", "d3a1", "g4m1",
        "bf109-f2", "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "he177", "hs129", "hurricane-mk2b", "il2m3", "il4", "ju52-3m", "ju87d", "ju88-a4", "ki43", "la5fn", "la7", "lancaster-b1", "me262-a1a",
        "mosquito-fb6", "p38j", "p39q", "p47b", "p47d-25", "p51d-25", "pe2", "po2", "spitfire-mk14", "spitfire-mk2a", "spitfire-mk9",
        "tempest-v", "tu2", "typhoon-1b", "wellington-bx", "ho229-v3", "me163-b1a", "yak1", "yak3", "yak9", "i16", "cr42", "mc202", "sm79",
        "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel",
    };

    public static bool UsesShowcaseCombatFx(string aircraftId) =>
        ShowcaseCombatFxAircraft.Contains(aircraftId);

    private static readonly Dictionary<string, FleetCombatFxModel.AirframeFxBounds> s_fxBoundsCache =
        new(StringComparer.Ordinal);
    private static readonly Dictionary<string, float> s_bladeRadiusCache = new(StringComparer.Ordinal);
    private static readonly Dictionary<string, FleetExhaustAndPropModel.NavLightAnchors> s_navAnchorsCache =
        new(StringComparer.Ordinal);
    private static readonly Dictionary<string, FleetExteriorKinematicsModel.GearRetractableMask> s_gearRetractableCache =
        new(StringComparer.Ordinal);
    private static ArrayMesh? s_navHaloQuadMesh;
    private static StandardMaterial3D? s_navBulbMaterial;

    private static readonly StringName NavParamNightFactor = "night_factor";
    private static readonly StringName NavParamFlareTime = "flare_time";
    private static readonly StringName NavParamDistanceScaleGain = "distance_scale_gain";
    private static readonly StringName NavParamMaxDistanceBoostM = "max_distance_boost_m";
    private static readonly StringName NavParamDistanceAttenuation = "distance_attenuation";
    private static readonly StringName NavParamDirectionalForward = "directional_forward";

    private static Vector3 ToGodotAxis(SpitfireExteriorMotionModel.Axis3 a) =>
        new Vector3(a.X, a.Y, a.Z).Normalized();

    private static readonly Vector3 SpitfireAileronLeftAxis = ToGodotAxis(SpitfireExteriorMotionModel.AileronLeftAxis);
    private static readonly Vector3 SpitfireAileronRightAxis = ToGodotAxis(SpitfireExteriorMotionModel.AileronRightAxis);
    private static readonly Vector3 SpitfireFlapLeftAxis = ToGodotAxis(SpitfireExteriorMotionModel.FlapLeftAxis);
    private static readonly Vector3 SpitfireFlapRightAxis = ToGodotAxis(SpitfireExteriorMotionModel.FlapRightAxis);
    private static readonly Vector3 SpitfireElevatorLeftAxis = ToGodotAxis(SpitfireExteriorMotionModel.ElevatorLeftAxis);
    private static readonly Vector3 SpitfireElevatorRightAxis = ToGodotAxis(SpitfireExteriorMotionModel.ElevatorRightAxis);
    private static readonly Vector3 SpitfireRudderAxis = ToGodotAxis(SpitfireExteriorMotionModel.RudderAxis);
    private static readonly Vector3 SpitfireRadiatorFlapAxis = ToGodotAxis(SpitfireExteriorMotionModel.RadiatorFlapAxis);
    private static readonly Vector3[] SpitfirePropBladeAxes =
    {
        Vector3.Right,
        Vector3.Up,
        Vector3.Left,
        Vector3.Down,
    };

    private static readonly StringName ExhaustPowerNorm = "power_norm";
    private static readonly StringName ExhaustDuskFactor = "dusk_factor";
    private static readonly StringName ExhaustTimeParam = "exhaust_time";
    private static readonly StringName ExhaustFlameCoreColor = "flame_core_color";
    private static readonly StringName ExhaustFlameTipColor = "flame_tip_color";
    private static readonly StringName ExhaustFlameIntensity = "flame_intensity";
    private static readonly StringName ExhaustShimmerIntensity = "shimmer_intensity";
    private static readonly StringName ExhaustJetMode = "jet_mode";
    private static readonly StringName ExhaustEnginePowers = "engine_powers";
    private static readonly StringName SmokeAgeParam = "smoke_age";
    private static readonly StringName SmokeLateralDriftScale = "lateral_drift_scale";
    private static readonly StringName SmokeTintDark = "smoke_tint_dark";
    private static readonly StringName SmokeTintLight = "smoke_tint_light";
    private static readonly StringName SmokeEngineAges = "engine_smoke_ages";

    private readonly record struct LodPropellerRig(Node3D?[] Propellers, Node3D[][] BladeGroups);

    private readonly List<Node3D> _propellers = new();
    private readonly List<LodPropellerRig> _lodPropellerRigs = new(3);
    private readonly float[] _propSpinAngles = new float[FleetExhaustAndPropModel.MaxEngines];
    private readonly HashSet<Node3D> _propBladeNodeSet = new();
    private readonly List<MeshInstance3D> _propDiscs = new();
    private static readonly StringName PropBlurRpmNorm = "rpm_norm";
    private static readonly StringName PropBlurSpinPhase = "spin_phase";
    private static readonly StringName PropBlurCockpitView = "cockpit_view";
    private static readonly StringName PropBlurTipVapour = "tip_vapour";
    private static readonly StringName PropBlurBladeCount = "blade_count";
    private static readonly StringName PropBlurInnerRadius = "inner_radius";
    private static readonly StringName PropBlurBladeColor = "blade_color";
    private static readonly StringName PropBlurTipColor = "tip_color";
    private static readonly StringName PropBlurTipBandStrength = "tip_band_strength";
    private readonly List<ShaderMaterial> _propBlurMaterials = new();
    private readonly List<float> _propBlurPhases = new();
    private FleetExhaustAndPropModel.PropBlurProfile _propBlurProfile;
    private FleetExhaustAndPropModel.ExhaustProfile _exhaustProfile;
    private FleetExhaustAndPropModel.ExhaustRuntimeState _exhaustState;
    private Node3D? _flapLeft;
    private Node3D? _flapRight;
    private Node3D? _gearMainLeft;
    private Node3D? _gearMainRight;
    private Node3D? _gearTail;
    private Node3D? _canopy;
    private Node3D? _legacyCanopyFrame;
    private readonly List<Node3D> _exteriorCanopyNodes = new();
    private Node3D? _fuselageCentre;
    private Node3D? _cockpitInterior;
    private MeshInstance3D? _twinSkin;
    private Mesh? _twinExteriorSkin;
    private Mesh? _twinCockpitSkin;
    private readonly List<Node3D> _lightningCanopyFittings = new();
    private readonly List<Node3D> _ar234NoseFittings = new();
    private readonly List<Node3D> _b26bHiddenFittings = new();
    private readonly List<Node3D> _ju88HiddenFittings = new();
    private readonly List<Node3D> _he111HiddenFittings = new();
    private readonly List<(MeshInstance3D Node, Mesh Exterior, Mesh? Cockpit)> _he111Cutaways = new();
    private readonly List<Node3D> _c47HiddenFittings = new();
    private readonly List<(MeshInstance3D Node, Mesh Exterior, Mesh? Cockpit)> _c47Cutaways = new();
    private readonly List<Node3D> _b17gHiddenFittings = new();
    private readonly List<(MeshInstance3D Node, Mesh Exterior, Mesh? Cockpit)> _b17gCutaways = new();
    private readonly List<Node3D> _b24jHiddenFittings = new();
    private readonly List<(MeshInstance3D Node, Mesh Exterior, Mesh? Cockpit)> _b24jCutaways = new();
    private readonly List<Node3D> _lancasterHiddenFittings = new();
    private readonly List<(MeshInstance3D Node, Mesh Exterior, Mesh? Cockpit)> _lancasterCutaways = new();
    private readonly List<Node3D> _halifaxHiddenFittings = new();
    private readonly List<(MeshInstance3D Node, Mesh Exterior, Mesh? Cockpit)> _halifaxCutaways = new();
    private readonly List<Node3D> _ju52HiddenFittings = new();
    private readonly List<(MeshInstance3D Node, Mesh Exterior, Mesh? Cockpit)> _ju52Cutaways = new();
    private IHeroCockpit? _heroCockpit;
    private FighterCockpit? _fighterCockpit;
    private bool _heroCockpitTried;
    private readonly Dictionary<string, Node3D> _needles = new();
    private DamageDecals? _damageDecals;
    private readonly AirframeDebrisModel _debrisModel = new();
    private MultiMesh? _debrisMultiMesh;
    private MultiMeshInstance3D? _debrisNode;
    private IGroundSurface? _debrisGround;
    private Func<IronSkies.FlightModel.Math.Vec3, double>? _debrisGroundHeight;
    private World.RenderOrigin? _debrisOrigin;
    private readonly Node3D?[] _partNodes = new Node3D?[AirframePartHierarchy.PartCount];
    private readonly Node3D?[] _stubNodes = new Node3D?[AirframePartHierarchy.PartCount];
    private bool _partNodesCached;
    private uint _syncedDetachedMask;
    private Node3D? _pilotLod0;
    private Node3D? _pilotLod1;
    private bool _useShowcaseExhaust;
    private bool _useShowcaseExterior;
    private bool _useFleetLivingExterior;
    private bool _useShowcaseCombatFx;
    private SpitfireCombatFx? _spitfireCombatFx;
    private readonly List<SpitfireExteriorRig> _spitfireExteriorRigs = new();
    private FleetExteriorKinematicsModel.KinematicsProfile _fleetKinematics;
    private FleetExteriorKinematicsModel.GearRetractableMask _gearRetractable =
        FleetExteriorKinematicsModel.GearRetractableMask.AllRetractable;
    private readonly List<FleetControlRig> _fleetControlRigs = new();
    private readonly HashSet<Node> _boundRigNodes = new();
    private SpitfireExteriorMotionModel.CanopyState _canopyState;
    private SpitfireExteriorMotionModel.WheelSpinState _wheelLeftSpin;
    private SpitfireExteriorMotionModel.WheelSpinState _wheelRightSpin;
    private SpitfireExteriorMotionModel.WheelSpinState _wheelTailSpin;
    private SpitfireExteriorMotionModel.CanopyOverrideMode _canopyOverrideMode =
        SpitfireExteriorMotionModel.CanopyOverrideMode.Auto;
    private float _canopyOverrideFraction;
    private float _lastCanopyOffsetM;
    private MeshInstance3D? _exhaustPlumes;
    private ShaderMaterial? _exhaustPlumeMaterial;
    private MeshInstance3D? _exhaustSmoke;
    private ShaderMaterial? _exhaustSmokeMaterial;
    private DirectionalLight3D? _sceneSun;
    private bool _sceneSunLookedUp;
    private readonly List<Node3D> _lods = new();
    private readonly List<(Node3D Ball, float RestY)> _liberatorBalls = new();
    private readonly Dictionary<string, Material> _lodMaterials = new();
    private Material? _airframeMaterial;
    // Shared across instances (rework defect 2): the decimated-LOD material copies
    // must be the same objects for every instance, or the merged-mesh cache keyed by
    // material would never hit for LOD1/2.
    private static readonly Dictionary<string, Material> _lodOverrides = new();
    private static Shader? s_canopyGlassShader;
    private static Texture2D? s_spitfireExtReflTex;
    private static readonly Dictionary<string, ShaderMaterial> s_exteriorCanopyMaterials =
        new(StringComparer.Ordinal);
    private static readonly List<ShaderMaterial> s_exteriorCanopyMaterialList = new();
    private static int s_lastCanopyAtmosphereRevision = -1;
    private static readonly StringName GlassParamOpticalTint = new("optical_tint");
    private static readonly StringName GlassParamBaseOpacity = new("base_opacity");
    private static readonly StringName GlassParamFresnelGain = new("fresnel_gain");
    private static readonly StringName GlassParamEnvReflStrength = new("env_refl_strength");
    private static readonly StringName GlassParamRoughness = new("glass_roughness");
    private static readonly StringName GlassParamEdgeStrength = new("edge_strength");
    private static readonly StringName GlassParamGrimeStrength = new("grime_strength");
    private static readonly StringName GlassParamReflector = new("reflector");
    private static readonly StringName GlassParamExteriorMode = new("exterior_mode");
    private static readonly StringName GlassParamLocalReflTex = new("local_refl_tex");
    private static readonly StringName GlassParamLocalReflStrength = new("local_refl_strength");
    private ShaderMaterial? _exteriorCanopyMaterial;
    private Sprite3D? _imposter;
    private bool _visibilityFxActive;
    private float _visibilityScale = 1.0f;
    private WheelContactShadows? _contactShadows;
    private WheelGroundFx? _wheelGroundFx;
    private bool _cockpitView;
    private bool _isPlayerAircraft;
    private FleetExhaustAndPropModel.NavLightAnchors _navAnchors;
    private bool _navAnchorsReady;
    private MeshInstance3D? _navBulbs;
    private MultiMeshInstance3D? _navHalos;
    private ShaderMaterial? _navHaloMaterial;
    private SpotLight3D? _landingSpotLight;
    private MultiMeshInstance3D? _landingLensHalo;
    private ShaderMaterial? _landingHaloMaterial;
    private float _lastNavIntensity = -1.0f;
    private float _lastLandingFactor = -1.0f;
    private float _navLightTime;

    /// <summary>Set false (--no-merge) to measure the pre-merge draw-call baseline.</summary>
    public static bool MergeEnabled = true;

    public bool HasActiveHeroCockpit => _heroCockpit?.Root.Visible == true || _fighterCockpit?.Root.Visible == true;

    /// <summary>Root of the visible detailed cockpit interior, or null outside the hero cockpit.</summary>
    public Node3D? ActiveCockpitRoot =>
        _heroCockpit?.Root.Visible == true ? _heroCockpit.Root
        : _fighterCockpit?.Root.Visible == true ? _fighterCockpit.Root
        : null;

    /// <summary>True when this visual drives its own showcase vortices/contrails (<see cref="SpitfireCombatFx"/>).</summary>
    public bool HandlesOwnCondensation => _spitfireCombatFx is not null;

    /// <summary>True when the aircraft's pooled muzzle-flash / fire dynamic OmniLight3D is currently active.</summary>
    public bool CombatLightVisible => _spitfireCombatFx?.CombatLightVisible ?? false;

    public void Build(string aircraftId, Color? tint = null)
    {
        if (!BeginBuild(aircraftId))
        {
            BuildWithoutModel(tint);
            return;
        }

        for (int stage = 0; stage < BuildStageCount; stage++)
        {
            RunBuildStage(stage);
        }
    }

    /// <summary>
    /// Starts a staged build (outside the scene tree) so multiplayer remote spawns can spread
    /// <see cref="BuildStageCount"/> stages across frames instead of stalling 10-28 ms in one frame.
    /// Returns <see langword="true"/> when <see cref="StepStagedBuild"/> must be called for stages
    /// <c>0..BuildStageCount-1</c>, or <see langword="false"/> if the primitive fallback completed.
    /// </summary>
    internal bool BeginStagedBuild(string aircraftId, Color? tint = null)
    {
        if (!BeginBuild(aircraftId))
        {
            BuildWithoutModel(tint);
            return false;
        }

        return true;
    }

    /// <summary>Runs one stage of a build started with <see cref="BeginStagedBuild"/>; returns true when finished.</summary>
    internal bool StepStagedBuild(int stage)
    {
        RunBuildStage(stage);
        return stage + 1 >= BuildStageCount;
    }

    /// <summary>
    /// The build is cut into stages so that a preload can spread them over frames (spec 0109). The
    /// order matters: the merge must come last, because the stages before it look nodes up by name.
    /// </summary>
    private const int BuildStageCount = 7;

    private static readonly string[] BuildStageNames =
    [
        "aircraft-stage-0", "aircraft-stage-1", "aircraft-stage-2", "aircraft-stage-3",
        "aircraft-stage-4", "aircraft-stage-5", "aircraft-stage-6",
    ];

    private FleetCombatFxModel.AirframeFxBounds _buildFxBounds;

    /// <summary>Loads and binds the model. False when this type has none.</summary>
    private bool BeginBuild(string aircraftId)
    {
        _aircraftId = aircraftId;
        _isJet = JetAircraft.Contains(aircraftId) || RocketAircraft.Contains(aircraftId);
        _useShowcasePropBlur = UsesShowcasePropBlur(aircraftId);
        _useShowcaseExhaust = UsesShowcaseExhaust(aircraftId);
        _useShowcaseExterior = UsesShowcaseExterior(aircraftId);
        _useFleetLivingExterior = !_useShowcaseExterior && UsesFleetLivingExterior(aircraftId);
        _fleetKinematics = _useFleetLivingExterior
            ? FleetExteriorKinematicsModel.ResolveProfile(aircraftId)
            : default;
        _gearRetractable = ResolveOrCacheGearRetractableMask(aircraftId);
        _useShowcaseCombatFx = UsesShowcaseCombatFx(aircraftId);
        _propBlurProfile = FleetExhaustAndPropModel.ResolvePropBlurProfile(aircraftId);
        _exhaustProfile = FleetExhaustAndPropModel.ResolveExhaustProfile(aircraftId);
        _exhaustState.Reset();
        _gearRigs.Clear();
        _plainGear.Clear();
        _boundRigNodes.Clear();
        _gearRigModel = LoadGearRigModel(aircraftId);
        string path = $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_lod0.glb";
        if (!ResourceLoader.Exists(path) || ResourceLoader.Load<PackedScene>(path) is not PackedScene scene)
        {
            return false;
        }

        _model = scene.Instantiate<Node3D>();
        AddChild(_model);
        ResolveNodes();
        return true;
    }

    private void RunBuildStage(int stage)
    {
        switch (stage)
        {
            case 0:
                InitializeExteriorFinishState();
                BindModelRigs(_model!);
                ConfigureMaterials();
                BuildPropDisc();
                BuildShowcaseExhaust();
                break;
            case 1:
                _buildFxBounds = ComputeOrGetFxBounds();
                ApplyExteriorMaterialBounds(in _buildFxBounds);
                BuildNavAndLandingLights(_buildFxBounds);
                BuildCombatFx(_buildFxBounds);
                _damageDecals = new DamageDecals();
                EnsureFractureBounds(null);
                _damageDecals.Build(_aircraftId, _model!, _fractureBounds, _cachedHitboxLayout);
                AddChild(_damageDecals);
                break;
            case 2:
                BuildWheelFx(_buildFxBounds,
                    WheelFxNode(LandingGearRigModel.LegSlot.MainLeft, _gearMainLeft),
                    WheelFxNode(LandingGearRigModel.LegSlot.MainRight, _gearMainRight),
                    WheelFxNode(LandingGearRigModel.LegSlot.Third, _gearTail));
                break;
            case 3:
                CacheLodMaterials();
                LoadLodLevel(1);
                break;
            case 4:
                LoadLodLevel(2);
                LoadPilot();
                BuildImposter();
                ApplyLodRangeToModel();
                break;
            case 5:
                if (MergeEnabled)
                {
                    MergeLod0();
                }
                break;
            default:
                // Merge same-material sibling meshes (static parts) into one surface per
                // material, per LOD (spec 0011 W2-09 follow-up). The contract nodes the
                // runtime animates (propellers, gear, flaps, ball turret) stay separate
                // parent nodes; only their static mesh children and the static airframe
                // are merged, so animation is preserved and the draw calls drop.
                if (MergeEnabled)
                {
                    MergeLods1And2();
                }

                FinalizeExteriorPbrInstances();
                break;
        }
    }

    private void BindModelRigs(Node3D model)
    {
        BindGearRig(model);
        BindLiberatorBallTurret(model);
        if (_useShowcaseExterior)
        {
            BindSpitfireExterior(model);
        }

        if (_useFleetLivingExterior)
        {
            BindFleetControlRig(model);
        }
    }

    private void BuildCombatFx(FleetCombatFxModel.AirframeFxBounds fxBounds)
    {
        if (!_useShowcaseCombatFx)
        {
            return;
        }

        Span<Vector3> propLocalPositions = stackalloc Vector3[4];
        int propCount = Math.Min(_propellers.Count, 4);
        for (int p = 0; p < propCount; p++)
        {
            propLocalPositions[p] = GetLocalPositionInVisual(_propellers[p]);
        }

        _spitfireCombatFx = new SpitfireCombatFx();
        AddChild(_spitfireCombatFx);
        _spitfireCombatFx.Build(
            _aircraftId,
            fxBounds,
            propLocalPositions[..propCount],
            _isJet,
            GetPropellerRadius(_aircraftId),
            hasModelBounds: fxBounds.WingtipX > 0.5f);
    }

    private void BuildWheelFx(
        FleetCombatFxModel.AirframeFxBounds fxBounds,
        Node3D? gearLeft, Node3D? gearRight, Node3D? gearTail, Node3D? fallback = null)
    {
        _contactShadows = new WheelContactShadows { Name = "WheelContactShadows" };
        _contactShadows.Build(this, _aircraftId, gearLeft, gearRight, gearTail, fallback);
        AddChild(_contactShadows);
        _wheelGroundFx = new WheelGroundFx { Name = "WheelGroundFx" };
        _wheelGroundFx.Build(this, _aircraftId, gearLeft, gearRight, gearTail, _isJet, fxBounds, fallback);
        AddChild(_wheelGroundFx);
    }

    private void BuildWithoutModel(Color? tint)
    {
        GD.Print($"[art] no model for {_aircraftId}; using the primitive fallback");
        BuildFallback(tint);
        BuildNavAndLandingLights(default);
        BuildWheelFx(default, null, null, null, _fallbackPlane as Node3D ?? _fallbackBomber);
    }

    private void BuildFallback(Color? tint)
    {
        if (_aircraftId.StartsWith("ju88", StringComparison.Ordinal)
            || _aircraftId.StartsWith("c47", StringComparison.Ordinal)
            || _aircraftId.StartsWith("b26", StringComparison.Ordinal)
            || _aircraftId.StartsWith("bf110", StringComparison.Ordinal))
        {
            var bomber = new BomberVisual();
            bomber.Build(tint);
            AddChild(bomber);
            _fallbackBomber = bomber;
        }
        else
        {
            var plane = new SpitfireVisual();
            plane.Build(tint);
            AddChild(plane);
            _fallbackPlane = plane;
        }
    }

    /// <summary>
    /// A billboard silhouette for the last few kilometres. The side view is a
    /// flat card; at this distance the aircraft is a handful of pixels.
    /// </summary>
    private void BuildImposter()
    {
        string path = $"res://assets/aircraft/{_aircraftId}/model/imposter.png";
        if (!ResourceLoader.Exists(path)
            || ResourceLoader.Load<Texture2D>(path) is not Texture2D texture)
        {
            return;
        }
        float length = _aircraftId switch
        {
            "hurricane-mk2b" => 9.82f,
            "la5fn" => 8.67f,
            "la7" => 8.67f,
            "yak1" => 8.48f,
            "yak9" => 8.55f,
            "il2m3" => 11.65f,
            "spitfire-mk2a" => 9.12f,
            "bf109-f2" => 8.94f,
            "yak3" => 8.52f,
            "i16" => 6.13f,
            "cr42" => 8.27f,
            "bf109-g6" => 9.07f,
            "bf109-k4" => 9.02f,
            "ju87d" => 11.50f,
            "d3a1" => 10.20f,
            "g4m1" => 19.97f,
            "hs129" => 9.75f,
            "ju88-a4" => 14.36f,
            "c47" => 19.43f,
            "b26b" => 17.726f,
            "b25j" => 16.13f,
            "a20g" => 14.655f,
            "b17g" => 22.78f,
            "b24j" => 20.47f,
            "lancaster-b1" => 21.18f,
            "halifax-b3" => 21.82f,
            "wellington-bx" => 18.31f,
            "pe2" => 12.66f,
            "il4" => 14.85f,
            "tu2" => 13.80f,
            "mosquito-fb6" => 12.47f,
            "he111-h16" => 16.40f,
            "bf110-g4" => 13.05f,
            "ju52-3m" => 18.88f,
            "sm79" => 16.20f,
            "p51d-25" => 9.83f,
            "fw190-a8" => 9.00f,
            "fw190-d9" => 10.20f,
            "p47b" => 10.67f,
            "p47d-25" => 11.00f,
            "typhoon-1b" => 9.732f,
            "tempest-v" => 10.26f,
            "spitfire-mk14" => 9.96f,
            "ar234-b2" => 12.64f,
            "me262-a1a" => 10.535f,
            "ho229-v3" => 7.15f,
            "me163-b1a" => 6.03f,
            "p38j" => 11.53f,
            "p39q" => 9.335f,
            _ => 9.55f,
        };
        _imposter = new Sprite3D
        {
            Texture = texture,
            Billboard = BaseMaterial3D.BillboardModeEnum.Enabled,
            Shaded = false,
            Modulate = Colors.White,
            PixelSize = length / (Mathf.Max(1.0f, texture.GetWidth()) * 0.88f),
            Position = new Vector3(0.0f, 0.35f, 0.0f),
            VisibilityRangeBegin = 1500.0f,
            VisibilityRangeEnd = 6000.0f,
            VisibilityRangeBeginMargin = 60.0f,
            VisibilityRangeEndMargin = 60.0f,
            VisibilityRangeFadeMode =
                GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = !_cockpitView && !_visibilityFxActive,
        };
        AddChild(_imposter);
    }

    /// <summary>
    /// Disables the legacy flat side-card imposter when <see cref="AircraftVisibilityFx"/>
    /// owns distant oriented silhouettes (ADR-0024).
    /// </summary>
    public void SetVisibilityFxActive(bool active)
    {
        if (_visibilityFxActive == active)
        {
            return;
        }

        _visibilityFxActive = active;
        if (_imposter is not null)
        {
            _imposter.Visible = !_cockpitView && !active;
        }
    }

    /// <summary>
    /// Applies bounded 3D mesh scale compensation (Enhanced mode only; strictly 1.0 otherwise).
    /// Dirty-checked to avoid redundant Transform3D updates.
    /// </summary>
    public void SetVisibilityScale(float scale)
    {
        float clamped = Mathf.Clamp(scale, 1.0f, 1.8f);
        if (MathF.Abs(clamped - Scale.X) <= 1e-4f)
        {
            return;
        }

        _visibilityScale = clamped;
        Scale = new Vector3(clamped, clamped, clamped);
    }

    public Node3D GetSmokeAnchor() =>
        FindChild("DamageSmokeAnchor", true, false) as Node3D ?? this;

    /// <summary>
    /// Synchronizes any active hero cockpit's night-lighting rig, interior canopy shader
    /// uniforms, and Spitfire rear-view mirror with <see cref="SkyAtmosphereModel.Current"/>.
    /// Zero allocations in steady state.
    /// </summary>
    public void SyncCockpitAtmosphere()
    {
        _heroCockpit?.SyncAtmosphere();
        _fighterCockpit?.SyncAtmosphere();
    }

    public void SetHumidityOverride(double relativeHumidity)
    {
        if (_spitfireCombatFx is not null)
        {
            _spitfireCombatFx.HumidityOverride = relativeHumidity;
        }
    }

    public void SetContrailsEnabled(bool enabled)
    {
        if (_spitfireCombatFx is not null)
        {
            _spitfireCombatFx.ContrailsEnabled = enabled;
        }
    }

    public void ResetCombatFx()
    {
        _spitfireCombatFx?.ResetState();
        _wheelGroundFx?.ResetState();
        _wheelLeftSpin.Reset();
        _wheelRightSpin.Reset();
        _wheelTailSpin.Reset();
    }

    public float CanopyOpenFraction => _canopyState.OpenFraction;

    /// <summary>True when this airframe has an articulated sliding canopy hood (Spec 0132).</summary>
    public bool HasMovableCanopy =>
        (_useShowcaseExterior && _spitfireExteriorRigs.Count > 0 && _spitfireExteriorRigs[0].CanopyHood is not null)
        || (_useFleetLivingExterior && _fleetKinematics.SlidingCanopyTravelM > 0.0f);

    /// <summary>Marks this visual as the local player aircraft (enables gear-down night landing light).</summary>
    public void SetIsPlayerAircraft(bool isPlayer) => _isPlayerAircraft = isPlayer;

    public void SetCanopyOverride(
        SpitfireExteriorMotionModel.CanopyOverrideMode mode,
        float fraction = 0.0f)
    {
        _isPlayerAircraft = true;
        _canopyOverrideMode = mode;
        _canopyOverrideFraction = fraction;
        if (mode != SpitfireExteriorMotionModel.CanopyOverrideMode.SmoothTarget)
        {
            _canopyState.Initialized = false;
        }
    }

    public bool HasFallingDebris => _debrisModel.ActiveCount > 0;

    /// <summary>Gives detached airframe chunks the ground they fall to and the frame they are drawn in.</summary>
    public void SetDebrisWorld(IGroundSurface ground, World.RenderOrigin origin)
    {
        _debrisOrigin = origin;
        _debrisGround = ground;
        _debrisGroundHeight ??= DebrisGroundHeight; // a lambda over "ground" would allocate on every call
    }

    private double DebrisGroundHeight(IronSkies.FlightModel.Math.Vec3 p) => _debrisGround!.HeightAt(p.X, p.Y);

    /// <summary>Updates per-wheel ground contact shadows against the terrain/airfield surface.</summary>
    public void UpdateGroundContact(
        IGroundSurface ground, World.RenderOrigin origin, IronSkies.FlightModel.Math.Vec3 positionEnu, double gearPosition)
    {
        SetDebrisWorld(ground, origin);
        double aglMeters = positionEnu.Z - ground.HeightAt(positionEnu.X, positionEnu.Y);
        _wheelGroundFx?.UpdateGroundContext(ground, origin, positionEnu, aglMeters);
        MeasureGearSquat(ground, origin, gearPosition, aglMeters);

        if (!Visible || gearPosition <= World.WheelContactShadowModel.MinGearForShadow)
        {
            _contactShadows?.HideAll();
            return;
        }

        _contactShadows?.UpdateTerrainGround(GlobalTransform, ground, origin, gearPosition, aglMeters);
    }

    /// <summary>Updates per-wheel ground contact shadows against a flat plane (e.g. Gallery apron).</summary>
    public void UpdateGroundContactFlat(double groundElevationY, double gearPosition)
    {
        _wheelGroundFx?.HideAndClear(disableForGallery: true);
        _contactShadows?.UpdateFlatGround(GlobalTransform, groundElevationY, gearPosition);
    }

    public void SetCockpitPanelOffset(Vector3 offset)
    {
        if (_heroCockpit is IShowcaseHeroCockpit showcaseCockpit)
        {
            showcaseCockpit.SetPanelOffset(offset);
        }
        else if (_heroCockpit is not null)
        {
            _heroCockpit.Root.Position = _cockpitView && _heroCockpit.Root.Visible ? offset : Vector3.Zero;
        }
        else if (_fighterCockpit is not null)
        {
            _fighterCockpit.Root.Position = _cockpitView && _fighterCockpit.Root.Visible ? offset : Vector3.Zero;
        }
    }

    public void SetExternalTransform(FlightModel.Math.Vec3 position, FlightModel.Math.Quat orientation) =>
        GlobalTransform = SimBridge.ToGodot(orientation, position);

    private static FleetExteriorKinematicsModel.GearRetractableMask ResolveOrCacheGearRetractableMask(
        string aircraftId)
    {
        if (string.IsNullOrEmpty(aircraftId))
        {
            return FleetExteriorKinematicsModel.GearRetractableMask.AllRetractable;
        }

        if (s_gearRetractableCache.TryGetValue(aircraftId, out FleetExteriorKinematicsModel.GearRetractableMask cached))
        {
            return cached;
        }

        FleetExteriorKinematicsModel.GearRetractableMask mask =
            GalleryShowcaseModel.HasFixedTailwheel(aircraftId)
                ? new FleetExteriorKinematicsModel.GearRetractableMask(true, true, false)
                : FleetExteriorKinematicsModel.GearRetractableMask.AllRetractable;

        string jsonPath = $"res://assets/aircraft/{aircraftId}/aircraft.json";
        if (FileAccess.FileExists(jsonPath))
        {
            try
            {
                AircraftDefinition def = AircraftLoader.Parse(FileAccess.GetFileAsString(jsonPath));
                mask = GalleryShowcaseModel.ResolveGearRetractableMask(def);
            }
            catch (Exception)
            {
                // Keep fallback mask when aircraft.json cannot be parsed.
            }
        }

        s_gearRetractableCache[aircraftId] = mask;
        return mask;
    }

}
