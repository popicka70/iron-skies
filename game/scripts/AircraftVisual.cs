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
        "me262-a1a",
    };

    // Fleet-wide layered motion-blur propeller disc shader across all 24 propeller aircraft.
    // Turbojets (ar234-b2, me262-a1a) keep static axial compressor faces untouched.
    private static readonly HashSet<string> ShowcasePropBlurAircraft = new(StringComparer.Ordinal)
    {
        "a20g", "b17g", "b24j", "b25j", "b26b",
        "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "ju52-3m", "ju88-a4", "lancaster-b1",
        "mosquito-fb6", "p38j", "p47d-25", "p51d-25", "spitfire-mk14", "spitfire-mk9",
        "tempest-v", "typhoon-1b",
    };

    public static bool UsesShowcasePropBlur(string aircraftId) =>
        ShowcasePropBlurAircraft.Contains(aircraftId);

    // Per-aircraft opt-in for the exterior seated pilot mesh (LOD0 + LOD1, dropped at LOD2,
    // hidden in cockpit view). Leaves all other aircraft unchanged.
    private static readonly HashSet<string> ShowcasePilotAircraft = new(StringComparer.Ordinal)
    {
        "spitfire-mk9",
    };

    public static bool UsesShowcasePilot(string aircraftId) =>
        ShowcasePilotAircraft.Contains(aircraftId);

    // Fleet-wide exhaust heat shimmer, dusk/night combustion flame tongues (or axial
    // turbine glow on jets), and engine-start cough smoke / spool haze across all 26 aircraft.
    // Preserves spitfire-mk9 Merlin 66 behavior 100% bit-identically.
    private static readonly HashSet<string> ShowcaseExhaustAircraft = new(StringComparer.Ordinal)
    {
        "a20g", "ar234-b2", "b17g", "b24j", "b25j", "b26b",
        "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "ju52-3m", "ju88-a4", "lancaster-b1", "me262-a1a",
        "mosquito-fb6", "p38j", "p47d-25", "p51d-25", "spitfire-mk14", "spitfire-mk9",
        "tempest-v", "typhoon-1b",
    };

    // Fleet-wide pilot-eye and panel life (engine-RPM vibration calibrated per airframe
    // class + G-induced head inertia across all 26 hero cockpits).
    private static readonly HashSet<string> ShowcaseCockpitLifeAircraft = new(StringComparer.Ordinal)
    {
        "a20g", "ar234-b2", "b17g", "b24j", "b25j", "b26b",
        "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "ju52-3m", "ju88-a4", "lancaster-b1", "me262-a1a",
        "mosquito-fb6", "p38j", "p47d-25", "p51d-25", "spitfire-mk14", "spitfire-mk9",
        "tempest-v", "typhoon-1b",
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
        "a20g", "ar234-b2", "b17g", "b24j", "b25j", "b26b",
        "bf109-g6", "bf109-k4", "bf110-g4", "c47", "fw190-a8", "fw190-d9",
        "halifax-b3", "he111-h16", "ju52-3m", "ju88-a4", "lancaster-b1", "me262-a1a",
        "mosquito-fb6", "p38j", "p47d-25", "p51d-25", "spitfire-mk14", "spitfire-mk9",
        "tempest-v", "typhoon-1b",
    };

    public static bool UsesShowcaseCombatFx(string aircraftId) =>
        ShowcaseCombatFxAircraft.Contains(aircraftId);

    private static readonly Dictionary<string, FleetCombatFxModel.AirframeFxBounds> s_fxBoundsCache =
        new(StringComparer.Ordinal);
    private static readonly Dictionary<string, FleetExhaustAndPropModel.NavLightAnchors> s_navAnchorsCache =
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
    private static readonly Vector3 SpitfireGearLeftAxis = ToGodotAxis(SpitfireExteriorMotionModel.MainGearLeftAxis);
    private static readonly Vector3 SpitfireGearRightAxis = ToGodotAxis(SpitfireExteriorMotionModel.MainGearRightAxis);
    private static readonly Vector3 SpitfireOleoLeftUpAxis = ToGodotAxis(SpitfireExteriorMotionModel.OleoLeftUpAxis);
    private static readonly Vector3 SpitfireOleoRightUpAxis = ToGodotAxis(SpitfireExteriorMotionModel.OleoRightUpAxis);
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

    private readonly List<Node3D> _propellers = new();
    private readonly List<Node3D[]> _propBladeGroups = new();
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
    private Node3D? _fuselageCentre;
    private Node3D? _cockpitInterior;
    private MeshInstance3D? _twinSkin;
    private Mesh? _twinExteriorSkin;
    private Mesh? _twinCockpitSkin;
    private readonly List<Node3D> _lightningCanopyFittings = new();
    private readonly List<Node3D> _ar234NoseFittings = new();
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
    private readonly List<FleetControlRig> _fleetControlRigs = new();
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
    private readonly List<LiberatorMechanisms> _liberatorMechanisms = new();
    private readonly List<AftFoldingGear> _aftFoldingGear = new();
    private readonly List<(Node3D? Left, Node3D? Right, Node3D? Nose)> _me262Gear = new();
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
        _aircraftId = aircraftId;
        _isJet = JetAircraft.Contains(aircraftId);
        _useShowcasePropBlur = UsesShowcasePropBlur(aircraftId);
        _useShowcaseExhaust = UsesShowcaseExhaust(aircraftId);
        _useShowcaseExterior = UsesShowcaseExterior(aircraftId);
        _useFleetLivingExterior = !_useShowcaseExterior && UsesFleetLivingExterior(aircraftId);
        _fleetKinematics = _useFleetLivingExterior
            ? FleetExteriorKinematicsModel.ResolveProfile(aircraftId)
            : default;
        _useShowcaseCombatFx = UsesShowcaseCombatFx(aircraftId);
        _propBlurProfile = FleetExhaustAndPropModel.ResolvePropBlurProfile(aircraftId);
        _exhaustProfile = FleetExhaustAndPropModel.ResolveExhaustProfile(aircraftId);
        _exhaustState.Reset();
        string path = $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_lod0.glb";
        if (ResourceLoader.Exists(path))
        {
            PackedScene? scene = ResourceLoader.Load<PackedScene>(path);
            if (scene is not null)
            {
                _model = scene.Instantiate<Node3D>();
                AddChild(_model);
                ResolveNodes();
                if (_aircraftId == "b24j")
                {
                    BindLiberatorMechanisms(_model);
                }
                else if (_aircraftId is "halifax-b3" or "mosquito-fb6")
                {
                    BindAftFoldingGear(_model);
                }
                else if (_aircraftId == "me262-a1a")
                {
                    BindMe262Gear(_model);
                }
                else if (_useShowcaseExterior)
                {
                    BindSpitfireExterior(_model);
                }

                if (_useFleetLivingExterior)
                {
                    BindFleetControlRig(_model);
                }

                ConfigureMaterials();
                BuildPropDisc();
                BuildShowcaseExhaust();
                FleetCombatFxModel.AirframeFxBounds fxBounds = ComputeOrGetFxBounds();
                BuildNavAndLandingLights(fxBounds);
                if (_useShowcaseCombatFx)
                {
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
                _damageDecals = new DamageDecals();
                _damageDecals.Build(aircraftId);
                AddChild(_damageDecals);
                _contactShadows = new WheelContactShadows { Name = "WheelContactShadows" };
                _contactShadows.Build(this, _gearMainLeft, _gearMainRight, _gearTail);
                AddChild(_contactShadows);
                _wheelGroundFx = new WheelGroundFx { Name = "WheelGroundFx" };
                _wheelGroundFx.Build(this, _aircraftId, _gearMainLeft, _gearMainRight, _gearTail, _isJet, fxBounds);
                AddChild(_wheelGroundFx);
                CacheLodMaterials();
                LoadLods();
                LoadPilot();
                BuildImposter();
                ApplyLodRangeToModel();
                // Merge same-material sibling meshes (static parts) into one surface per
                // material, per LOD (spec 0011 W2-09 follow-up). The contract nodes the
                // runtime animates (propellers, gear, flaps, ball turret) stay separate
                // parent nodes; only their static mesh children and the static airframe
                // are merged, so animation is preserved and the draw calls drop.
                if (MergeEnabled)
                {
                    MergeStaticSurfaces();
                }

                return;
            }
        }

        GD.Print($"[art] no model for {aircraftId}; using the primitive fallback");
        BuildFallback(tint);
        BuildNavAndLandingLights(default);
        _contactShadows = new WheelContactShadows { Name = "WheelContactShadows" };
        _contactShadows.Build(this, null, null, null, _fallbackPlane as Node3D ?? _fallbackBomber);
        AddChild(_contactShadows);
        _wheelGroundFx = new WheelGroundFx { Name = "WheelGroundFx" };
        _wheelGroundFx.Build(this, _aircraftId, null, null, null, _isJet, default, _fallbackPlane as Node3D ?? _fallbackBomber);
        AddChild(_wheelGroundFx);
    }

    // Contract nodes the runtime animates (UpdateEngines / SetCockpitView): these stay
    // separate so the propellers, gear, flaps and ball turret still move. The control
    // surfaces are included so a future animation pass can drive them without a rebuild.
    private static readonly System.Collections.Generic.HashSet<string> ContractNodes =
        new(StringComparer.Ordinal)
        {
            "Propeller", "PropellerL", "PropellerR", "PropellerL1", "PropellerR1",
            "PropellerL2", "PropellerR2", "PropBlade0", "PropBlade1", "PropBlade2", "PropBlade3",
            "FlapL", "FlapR", "AileronL", "AileronR",
            "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR", "GearMainL",
            "GearMainR", "GearTail", "GearOleoL", "GearOleoR", "GearOleoPistonL", "GearOleoPistonR",
            "GearWheelL", "GearWheelR", "GearWheelTail", "GearTailWheel", "GearNoseWheel",
            "GearTyreMainL", "GearTyreMainR", "GearTyreTail",
            "GearTyreHubL", "GearTyreHubR", "GearTyreHubTail",
            "Canopy", "CanopyFrameLegacy", "CanopyHood",
            "CanopyHoodGlass", "CanopyHoodFrame", "RadiatorFlap", "RadiatorFlapL", "RadiatorFlapR",
            "FuselageCenter",
            "CockpitInterior", "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
            "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
            "BallTurretLift", "DamageSmokeAnchor",
        };

    /// <summary>
    /// Merges the static sibling mesh surfaces of every LOD into one surface per
    /// material (spec 0011 W2-09 follow-up, rework round 1). The runtime finds and
    /// animates the contract parent nodes (propellers, gear, flaps, ball turret) by
    /// name; only the static mesh children under them and the static airframe are
    /// merged, so animation is preserved. The merge bakes each child's local
    /// transform into the vertices and keeps the visibility range.
    ///
    /// Surfaces are grouped per (mesh, surface index) by that surface's own active
    /// material (rework defect 1: a multi-surface mesh must not be grouped by
    /// surface 0's material and have all its surfaces rendered with it). The merged
    /// ArrayMesh is cached per (aircraft id, LOD, node path) and shared by every
    /// instance (rework defect 2: 36-54 bombers must not each own private meshes --
    /// VRAM xN -- and a mid-flight spawn must not re-merge on the main thread). The
    /// first-merge (cache miss) cost is routed through StreamBudget/PerfTrace.
    /// </summary>
    private void MergeStaticSurfaces()
    {
        long start = Stopwatch.GetTimestamp();
        if (_model is not null)
        {
            MergeNode(_model, 0, "");
        }

        for (int i = 0; i < _lods.Count; i++)
        {
            MergeNode(_lods[i], i + 1, "");
        }

        LastMergeMilliseconds =
            (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency;
        if (LastMergeMilliseconds > 0.0)
        {
            // The merge runs inside Build, which also happens when an AI aircraft
            // spawns mid-flight: charge the first (cache miss) cost to the shared
            // stream budget and the perf trace so a spawn stall names the merge.
            StreamBudget.Consume(LastMergeMilliseconds);
            PerfTrace.AddAircraftMerge(LastMergeMilliseconds);
        }
    }

    /// <summary>
    /// Shared merged-mesh cache (rework defect 2): the merged ArrayMesh for a
    /// (aircraft id, LOD, node path) is built once and shared by every instance, so
    /// instances share the same ArrayMesh resources (VRAM) and only the first
    /// instance pays the merge cost. The MeshInstance3D nodes stay per-instance.
    /// The tint is fallback-only (BuildFallback), so it is not part of the key.
    /// </summary>
    private static readonly Dictionary<(string Aircraft, int Lod, string Path), Mesh>
        MergedMeshCache = new();

    /// <summary>Total milliseconds the last Build spent merging (0 when disabled).</summary>
    public static double LastMergeMilliseconds { get; private set; }

    /// <summary>
    /// Types already pre-built by <see cref="Warm"/> this process. The merged-mesh cache
    /// and the LOD material copies are static, so a warmed type's first real
    /// <see cref="Build"/> is a cache hit: no GLB parse, no static-surface merge.
    /// </summary>
    private static readonly HashSet<string> _warmedTypes = new(StringComparer.Ordinal);

    /// <summary>True when <see cref="Warm"/> has already built this type this process.</summary>
    public static bool IsWarmed(string aircraftId) => _warmedTypes.Contains(aircraftId);

    /// <summary>
    /// Pre-builds one hidden instance of <paramref name="aircraftId"/> so the GLB load,
    /// the LOD build and the static-surface merge run at load (single-player) or when the
    /// type first becomes possible (multiplayer), not on the frame the first real instance
    /// is shown. The hidden node is freed immediately; the merged meshes and the LOD
    /// material copies are static and stay cached, so the next real Build is a cache hit.
    /// Idempotent (a second call for the same type is a no-op).
    /// </summary>
    public static void Warm(string aircraftId)
    {
        if (!_warmedTypes.Add(aircraftId))
        {
            return;
        }

        var warm = new AircraftVisual();
        warm.Build(aircraftId);
        warm.Free();
    }

    private void MergeNode(Node3D node, int lodLevel, string path)
    {
        for (int i = node.GetChildCount() - 1; i >= 0; i--)
        {
            if (node.GetChild(i) is Node3D child)
            {
                MergeNode(child, lodLevel, path + "/" + child.Name);
            }
        }

        // Collect the static (mesh, surface) pairs grouped by the surface's own
        // material. A multi-surface mesh contributes one entry per surface, so a
        // surface with a different material is never merged under surface 0's.
        var groups = new Dictionary<Material, List<(MeshInstance3D Mesh, int Surface)>>();
        var staticMeshes = new List<MeshInstance3D>();
        foreach (Node child in node.GetChildren())
        {
            if (child is not MeshInstance3D mesh
                || mesh.Mesh is not Mesh source
                || source.GetSurfaceCount() == 0)
            {
                continue;
            }

            // Keep the animated contract nodes, tracked prop blades (so cuffs never merge
            // into visible spinner/hub meshes), and runtime prop discs separate.
            if (ContractNodes.Contains(mesh.Name) || mesh == _twinSkin || _lightningCanopyFittings.Contains(mesh)
                || _ar234NoseFittings.Contains(mesh) || _he111HiddenFittings.Contains(mesh)
                || IsHe111Cutaway(mesh) || _c47HiddenFittings.Contains(mesh) || IsC47Cutaway(mesh)
                || _b17gHiddenFittings.Contains(mesh) || IsB17gCutaway(mesh)
                || _b24jHiddenFittings.Contains(mesh) || IsB24jCutaway(mesh)
                || _lancasterHiddenFittings.Contains(mesh) || IsLancasterCutaway(mesh)
                || _halifaxHiddenFittings.Contains(mesh) || IsHalifaxCutaway(mesh)
                || _ju52HiddenFittings.Contains(mesh) || IsJu52Cutaway(mesh)
                || _propBladeNodeSet.Contains(mesh)
                || mesh.Name.ToString().StartsWith("PropDisc_", StringComparison.Ordinal))
            {
                continue;
            }

            for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
            {
                Material? material = mesh.GetActiveMaterial(surface) as Material
                    ?? mesh.MaterialOverride;
                if (material is null)
                {
                    continue;
                }

                if (!groups.TryGetValue(material, out List<(MeshInstance3D, int)>? list))
                {
                    list = new List<(MeshInstance3D, int)>();
                    groups[material] = list;
                }

                list.Add((mesh, surface));
            }

            staticMeshes.Add(mesh);
        }

        if (staticMeshes.Count == 0)
        {
            return;
        }

        // Only merge when at least one material has 2+ surfaces (a real draw-call
        // win); a set of single-surface materials is left untouched.
        bool anyMerge = false;
        foreach (List<(MeshInstance3D, int)> list in groups.Values)
        {
            if (list.Count >= 2)
            {
                anyMerge = true;
                break;
            }
        }

        if (!anyMerge)
        {
            return;
        }

        Mesh mergedMesh;
        if (MergedMeshCache.TryGetValue((_aircraftId, lodLevel, path), out Mesh? cached))
        {
            mergedMesh = cached;
        }
        else
        {
            mergedMesh = BuildMergedMesh(groups);
            MergedMeshCache[(_aircraftId, lodLevel, path)] = mergedMesh;
        }

        // Replace the static children with one merged node. The visibility range is
        // uniform per LOD (ApplyLodRangeToModel / LoadLods set it on every mesh), so
        // the first mesh's range is the merged node's range.
        MeshInstance3D first = staticMeshes[0];
        var merged = new MeshInstance3D
        {
            Name = first.Name + "_merged",
            Mesh = mergedMesh,
            VisibilityRangeBegin = first.VisibilityRangeBegin,
            VisibilityRangeEnd = first.VisibilityRangeEnd,
            VisibilityRangeBeginMargin = first.VisibilityRangeBeginMargin,
            VisibilityRangeEndMargin = first.VisibilityRangeEndMargin,
            VisibilityRangeFadeMode = first.VisibilityRangeFadeMode,
            CastShadow = first.CastShadow,
        };
        node.AddChild(merged);
        foreach (MeshInstance3D instance in staticMeshes)
        {
            node.RemoveChild(instance);
            instance.QueueFree();
        }
    }

    /// <summary>
    /// Builds one surface per material from the grouped (mesh, surface) pairs, with
    /// each child's local transform baked into the vertices and the surface's own
    /// material set on the merged surface (so every merged surface keeps its
    /// original material). Materials are ordered by instance id for a deterministic
    /// cache image.
    /// </summary>
    private static Mesh BuildMergedMesh(
        Dictionary<Material, List<(MeshInstance3D Mesh, int Surface)>> groups)
    {
        var materials = new List<Material>(groups.Keys);
        materials.Sort((a, b) => a.GetInstanceId().CompareTo(b.GetInstanceId()));

        var merged = new ArrayMesh();
        for (int m = 0; m < materials.Count; m++)
        {
            // Godot 4.7 surfaces are System arrays (Vector3[]/Vector4[]/Color[]/
            // Vector2[]/int[]); read them with the Variant As*Array conversions (no
            // packed-array type in the C# API).
            var vertices = new List<Vector3>();
            var normals = new List<Vector3>();
            var tangents = new List<float>();
            var colors = new List<Color>();
            var uvs = new List<Vector2>();
            var uvs2 = new List<Vector2>();
            var indices = new List<int>();
            int baseIndex = 0;

            foreach ((MeshInstance3D instance, int surface) in groups[materials[m]])
            {
                Mesh mesh = instance.Mesh!;
                Transform3D xform = instance.Transform;
                Basis basis = xform.Basis;
                Godot.Collections.Array arrays = mesh.SurfaceGetArrays(surface);
                var v = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                var n = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
                var t = arrays[(int)Mesh.ArrayType.Tangent].AsVector4Array();
                var c = arrays[(int)Mesh.ArrayType.Color].AsColorArray();
                var uv = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
                var uv2 = arrays[(int)Mesh.ArrayType.TexUV2].AsVector2Array();
                var idx = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                for (int i = 0; i < v.Length; i++)
                {
                    vertices.Add(xform * v[i]);
                    normals.Add((basis * n[i]).Normalized());
                    Vector4 tan = t[i];
                    Vector3 tanXyz = new Vector3(tan.X, tan.Y, tan.Z);
                    tanXyz = basis * tanXyz;
                    // The tangent slot is a packed float array (4 floats per vertex).
                    tangents.Add(tanXyz.X);
                    tangents.Add(tanXyz.Y);
                    tangents.Add(tanXyz.Z);
                    tangents.Add(tan.W);
                    colors.Add(i < c.Length ? c[i] : Colors.White);
                    uvs.Add(i < uv.Length ? uv[i] : Vector2.Zero);
                    uvs2.Add(i < uv2.Length ? uv2[i] : Vector2.Zero);
                }

                for (int i = 0; i < idx.Length; i++)
                {
                    indices.Add(idx[i] + baseIndex);
                }

                baseIndex += v.Length;
            }

            var arraysOut = new Godot.Collections.Array();
            arraysOut.Resize((int)Mesh.ArrayType.Max);
            arraysOut[(int)Mesh.ArrayType.Vertex] = vertices.ToArray();
            arraysOut[(int)Mesh.ArrayType.Normal] = normals.ToArray();
            arraysOut[(int)Mesh.ArrayType.Tangent] = tangents.ToArray();
            arraysOut[(int)Mesh.ArrayType.Color] = colors.ToArray();
            arraysOut[(int)Mesh.ArrayType.TexUV] = uvs.ToArray();
            arraysOut[(int)Mesh.ArrayType.TexUV2] = uvs2.ToArray();
            arraysOut[(int)Mesh.ArrayType.Index] = indices.ToArray();
            merged.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arraysOut);
            merged.SurfaceSetMaterial(m, materials[m]);
        }

        return merged;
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

    private void ResolveNodes()
    {
        _propellers.Clear();
        _propBladeGroups.Clear();
        _propBladeNodeSet.Clear();
        foreach (string name in new[] { "Propeller", "PropellerL", "PropellerR", "PropellerL1", "PropellerR1", "PropellerL2", "PropellerR2" })
        {
            if (FindChild(name, true, false) is Node3D propeller)
            {
                _propellers.Add(propeller);
                var blades = new List<Node3D>();
                if (!_isJet && _aircraftId != "spitfire-mk9")
                {
                    foreach (Node child in propeller.GetChildren())
                    {
                        if (child is Node3D child3D && FleetExhaustAndPropModel.IsPropellerBladeNodeName(child3D.Name))
                        {
                            blades.Add(child3D);
                            _propBladeNodeSet.Add(child3D);
                        }
                    }
                }
                _propBladeGroups.Add(blades.ToArray());
            }
        }
        _flapLeft = FindChild("FlapL", true, false) as Node3D;
        _flapRight = FindChild("FlapR", true, false) as Node3D;
        _gearMainLeft = FindChild("GearMainL", true, false) as Node3D;
        _gearMainRight = FindChild("GearMainR", true, false) as Node3D;
        _gearTail = FindChild("GearTail", true, false) as Node3D;
        _canopy = FindChild("Canopy", true, false) as Node3D;
        _legacyCanopyFrame = FindChild("CanopyFrameLegacy", true, false) as Node3D;
        _fuselageCentre = FindChild("FuselageCenter", true, false) as Node3D;
        _cockpitInterior = FindChild("CockpitInterior", true, false) as Node3D;
        if (_aircraftId is "p38j" or "mosquito-fb6" or "ar234-b2" or "he111-h16" or "c47")
        {
            _twinSkin = _model?.FindChild("ExteriorSkin", true, false) as MeshInstance3D;
        }
        else if (_aircraftId is "bf110-g4" or "a20g" or "ju88-a4" or "b25j" or "b26b")
        {
            _twinSkin = _model?.FindChild("ExteriorStatic", true, false) as MeshInstance3D;
        }
        if (_aircraftId == "ar234-b2" && _model is not null)
        {
            foreach (string fittingName in new[] { "ExteriorGlass", "ExteriorFrame" })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _ar234NoseFittings.Add(fitting);
                }
            }
        }
        if (_aircraftId == "he111-h16" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket", "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _he111HiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark", "ExteriorLeather",
                         "ExteriorExhaustBore", "ExteriorMetalHub", "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _he111Cutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "c47" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorLeather", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _c47HiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorDark", "ExteriorMetalHub", "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _c47Cutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "b17g" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _b17gHiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorDark", "ExteriorLeather", "ExteriorMetalHub", "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _b17gCutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "b24j" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _b24jHiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorLeather", "ExteriorMetalHub",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _b24jCutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "lancaster-b1" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _lancasterHiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorDark", "ExteriorLeather", "ExteriorMetalHub",
                         "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _lancasterCutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "halifax-b3" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInterior", "ExteriorPilotJacket",
                         "ExteriorPilotMaeWest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _halifaxHiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorFrame", "ExteriorCockpitDark",
                         "ExteriorDark", "ExteriorLeather", "ExteriorMetalHub",
                         "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _halifaxCutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "ju52-3m" && _model is not null)
        {
            foreach (string fittingName in new[]
                     {
                         "ExteriorInteriorRlm02", "ExteriorInteriorRlm66",
                         "ExteriorPilotJacket", "ExteriorPilotLifeVest", "ExteriorPilotSkin",
                     })
            {
                if (_model.FindChild(fittingName, true, false) is Node3D fitting)
                {
                    _ju52HiddenFittings.Add(fitting);
                }
            }
            foreach (string cutName in new[]
                     {
                         "ExteriorGlass", "ExteriorOpticalGlass", "ExteriorFrame",
                         "ExteriorCockpitDark", "ExteriorDark", "ExteriorLeather",
                         "ExteriorMetalHub", "ExteriorMetalStrut",
                     })
            {
                if (_model.FindChild(cutName, true, false) is MeshInstance3D cutMesh && cutMesh.Mesh is Mesh extMesh)
                {
                    _ju52Cutaways.Add((cutMesh, extMesh, null));
                }
            }
        }
        if (_aircraftId == "p38j")
        {
            foreach (Node child in _canopy?.GetParent().GetChildren() ?? [])
            {
                string name = child.Name;
                if (child is Node3D fitting && (name.StartsWith("CanopyFrame", StringComparison.Ordinal)
                    || name is "CanopyRailL" or "CanopyRailR" or "ExteriorGlass"))
                {
                    _lightningCanopyFittings.Add(fitting);
                }
            }
        }

        _needles.Clear();
        foreach (string name in new[]
                 {
                     "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
                     "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
                 })
        {
            if (FindChild(name, true, false) is Node3D needle)
            {
                _needles[name] = needle;
            }
        }

        // Exterior views should not see the bare cockpit tub through the glass.
        if (_cockpitInterior is not null)
        {
            _cockpitInterior.Visible = false;
        }
    }

    private static ShaderMaterial GetOrCreateExteriorCanopyMaterial(string aircraftId)
    {
        if (s_exteriorCanopyMaterials.TryGetValue(aircraftId, out ShaderMaterial? cached))
        {
            SyncExteriorCanopyAtmosphere();
            return cached;
        }

        s_canopyGlassShader ??= GD.Load<Shader>("res://assets/shaders/spitfire_canopy_glass.gdshader");
        FleetCanopyGlassModel.ExteriorGlassProfile profile =
            FleetCanopyGlassModel.GetExteriorGlassParams(aircraftId);

        var extGlass = new ShaderMaterial
        {
            Shader = s_canopyGlassShader,
            ResourceName = string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal)
                ? "spitfire_exterior_glass"
                : $"fleet_exterior_glass_{aircraftId}",
        };
        extGlass.SetShaderParameter(
            GlassParamOpticalTint,
            new Color(profile.OpticalTintR, profile.OpticalTintG, profile.OpticalTintB));
        extGlass.SetShaderParameter(GlassParamBaseOpacity, profile.BaseOpacity);
        extGlass.SetShaderParameter(GlassParamFresnelGain, profile.FresnelGain);
        extGlass.SetShaderParameter(GlassParamEnvReflStrength, profile.EnvReflectionStrength);
        extGlass.SetShaderParameter(GlassParamRoughness, profile.GlassRoughness);
        extGlass.SetShaderParameter(GlassParamEdgeStrength, profile.EdgeStrength);
        extGlass.SetShaderParameter(GlassParamGrimeStrength, profile.GrimeStrength);
        extGlass.SetShaderParameter(GlassParamReflector, false);
        extGlass.SetShaderParameter(GlassParamExteriorMode, true);
        if (profile.UseSpitfireLocalReflectionTex && profile.LocalReflectionStrength > 0.0f)
        {
            s_spitfireExtReflTex ??= ResourceLoader.Load<Texture2D>(
                "res://assets/aircraft/spitfire-mk9/model/textures/spitfire_canopy_refl_ext.png");
            if (s_spitfireExtReflTex is not null)
            {
                extGlass.SetShaderParameter(GlassParamLocalReflTex, s_spitfireExtReflTex);
                extGlass.SetShaderParameter(GlassParamLocalReflStrength, profile.LocalReflectionStrength);
            }
        }
        else
        {
            extGlass.SetShaderParameter(GlassParamLocalReflStrength, 0.0f);
        }

        World.SkyAtmosphereApplier.ApplyToCanopyMaterial(extGlass);
        s_exteriorCanopyMaterials[aircraftId] = extGlass;
        s_exteriorCanopyMaterialList.Add(extGlass);
        if (s_lastCanopyAtmosphereRevision != World.SkyAtmosphereModel.CurrentRevision)
        {
            SyncExteriorCanopyAtmosphere();
        }
        return extGlass;
    }

    /// <summary>
    /// Synchronizes all active fleet exterior Fresnel canopy materials whenever
    /// <see cref="World.SkyAtmosphereModel.CurrentRevision"/> advances. Zero cost and
    /// zero allocations in steady state.
    /// </summary>
    public static void SyncExteriorCanopyAtmosphere()
    {
        int rev = World.SkyAtmosphereModel.CurrentRevision;
        if (s_lastCanopyAtmosphereRevision == rev)
        {
            return;
        }

        s_lastCanopyAtmosphereRevision = rev;
        for (int i = 0; i < s_exteriorCanopyMaterialList.Count; i++)
        {
            World.SkyAtmosphereApplier.ApplyToCanopyMaterial(s_exteriorCanopyMaterialList[i]);
        }
    }

    private void ConfigureMaterials()
    {
        _exteriorCanopyMaterial = null;
        if (_model is null)
        {
            return;
        }

        foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is not MeshInstance3D meshInstance || meshInstance.Mesh is null)
            {
                continue;
            }

            int surfaceCount = meshInstance.Mesh.GetSurfaceCount();
            bool anySurfaceCanopyGlass = false;
            bool allSurfacesCanopyGlass = surfaceCount > 0;
            for (int surface = 0; surface < surfaceCount; surface++)
            {
                if (meshInstance.GetActiveMaterial(surface) is not BaseMaterial3D material)
                {
                    allSurfacesCanopyGlass = false;
                    continue;
                }

                if (material.ResourceName.Contains("airframe", StringComparison.OrdinalIgnoreCase))
                {
                    // The model now ships a packed UV atlas with baked normal/AO/ORM
                    // maps, so the material must sample UVs. Triplanar would
                    // misalign those UV-space maps (it was a blockout shortcut).
                    material.CullMode = BaseMaterial3D.CullModeEnum.Back;
                    allSurfacesCanopyGlass = false;
                }
                else if (FleetCanopyGlassModel.IsExteriorCanopyGlassMaterial(_aircraftId, material.ResourceName))
                {
                    ShaderMaterial extGlass = GetOrCreateExteriorCanopyMaterial(_aircraftId);
                    _exteriorCanopyMaterial = extGlass;
                    meshInstance.SetSurfaceOverrideMaterial(surface, extGlass);
                    anySurfaceCanopyGlass = true;
                }
                else
                {
                    allSurfacesCanopyGlass = false;
                }
            }

            if (anySurfaceCanopyGlass && allSurfacesCanopyGlass && _exteriorCanopyMaterial is not null)
            {
                // Dedicated glazing mesh (Canopy, CanopyHoodGlass, ExteriorGlass, turrets):
                // bind MaterialOverride so bomber cockpit cutaway mesh swaps preserve the shader
                // and disable shadow casting on pure glass domes.
                meshInstance.MaterialOverride = _exteriorCanopyMaterial;
                meshInstance.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            }
            else if (anySurfaceCanopyGlass
                && string.Equals(_aircraftId, "spitfire-mk9", StringComparison.Ordinal)
                && string.Equals(meshInstance.Name, "CanopyFrameLegacy", StringComparison.Ordinal))
            {
                // Preserve exact Spitfire LF Mk IX legacy shadow-casting parity.
                meshInstance.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            }
        }
    }

    /// <summary>Collect the LOD0 materials so the material-less LOD meshes can reuse them.</summary>
    private void CacheLodMaterials()
    {
        _lodMaterials.Clear();
        _airframeMaterial = null;
        if (_model is null)
        {
            return;
        }
        foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is not MeshInstance3D mesh || mesh.Mesh is null
                || mesh.Mesh.GetSurfaceCount() == 0)
            {
                continue;
            }
            if (mesh.GetActiveMaterial(0) is Material material)
            {
                _lodMaterials[mesh.Name] = material;
                if (material.ResourceName.Contains("airframe", StringComparison.OrdinalIgnoreCase))
                {
                    _airframeMaterial = material;
                }
            }
        }
    }

    private void LoadLods()
    {
        for (int level = 1; level <= 2; level++)
        {
            string path = $"res://assets/aircraft/{_aircraftId}/model/{_aircraftId}_lod{level}.glb";
            if (!ResourceLoader.Exists(path)
                || ResourceLoader.Load<PackedScene>(path) is not PackedScene scene)
            {
                continue;
            }
            if (scene is null)
            {
                continue;
            }
            Node3D lod = scene.Instantiate<Node3D>();
            AddChild(lod);
            _lods.Add(lod);
            if (_aircraftId == "b24j")
            {
                BindLiberatorMechanisms(lod);
            }
            else if (_aircraftId is "halifax-b3" or "mosquito-fb6")
            {
                BindAftFoldingGear(lod);
            }
            else if (_aircraftId == "me262-a1a")
            {
                BindMe262Gear(lod);
            }
            else if (_useShowcaseExterior)
            {
                BindSpitfireExterior(lod);
            }

            if (_useFleetLivingExterior)
            {
                BindFleetControlRig(lod);
            }

            float begin = level == 1 ? 140.0f : 500.0f;
            float end = level == 1 ? 520.0f : 1600.0f;
            foreach (Node node in lod.FindChildren("*", "MeshInstance3D", true, false))
            {
                if (node is not MeshInstance3D mesh)
                {
                    continue;
                }
                Material? material = _lodMaterials.TryGetValue(mesh.Name, out Material? cached)
                    ? cached : _airframeMaterial;
                if (material is not null)
                {
                    mesh.MaterialOverride = LodMaterial(material);
                    if (_exteriorCanopyMaterial is not null
                        && ReferenceEquals(material, _exteriorCanopyMaterial))
                    {
                        mesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                    }
                }
                ApplyLodRange(mesh, begin, end);
            }
        }
    }

    /// <summary>
    /// The decimated LOD meshes have inconsistent winding, so their shared
    /// material must not back-cull; duplicate it once per material and keep the
    /// textures. Shader materials (such as the fleet exterior Fresnel canopy shader,
    /// which already sets <c>cull_disabled</c>) are returned directly so LOD0/1/2
    /// share the exact live instance for atmosphere updates and merged-mesh caching.
    /// </summary>
    private static Material LodMaterial(Material source)
    {
        if (source is ShaderMaterial)
        {
            return source;
        }
        string key = source.ResourceName;
        if (_lodOverrides.TryGetValue(key, out Material? cached))
        {
            return cached;
        }
        Material copy = (Material)source.Duplicate();
        if (copy is BaseMaterial3D baseMaterial)
        {
            baseMaterial.CullMode = BaseMaterial3D.CullModeEnum.Disabled;
        }
        _lodOverrides[key] = copy;
        return copy;
    }

    private static void ApplyLodRange(GeometryInstance3D instance, float begin, float end)
    {
        instance.VisibilityRangeBegin = begin;
        instance.VisibilityRangeEnd = end;
        instance.VisibilityRangeBeginMargin = 30.0f;
        instance.VisibilityRangeEndMargin = 30.0f;
        instance.VisibilityRangeFadeMode =
            GeometryInstance3D.VisibilityRangeFadeModeEnum.Self;
    }

    private void LoadPilot()
    {
        if (!UsesShowcasePilot(_aircraftId))
        {
            return;
        }

        _pilotLod0 = LoadPilotLod(
            $"res://assets/aircraft/{_aircraftId}/model/{_aircraftId}_pilot.glb",
            "PilotLod0", 0.0f, 160.0f);
        _pilotLod1 = LoadPilotLod(
            $"res://assets/aircraft/{_aircraftId}/model/{_aircraftId}_pilot_lod1.glb",
            "PilotLod1", 140.0f, 520.0f);
    }

    private Node3D? LoadPilotLod(string path, string nodeName, float begin, float end)
    {
        if (!ResourceLoader.Exists(path)
            || ResourceLoader.Load<PackedScene>(path) is not PackedScene scene)
        {
            return null;
        }

        Node3D pilot = scene.Instantiate<Node3D>();
        pilot.Name = nodeName;
        pilot.Visible = !_cockpitView;
        AddChild(pilot);
        foreach (Node node in pilot.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is GeometryInstance3D instance)
            {
                ApplyLodRange(instance, begin, end);
            }
        }
        return pilot;
    }

    private void ApplyLodRangeToModel()
    {
        if (_model is null)
        {
            return;
        }
        foreach (Node node in _model.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is GeometryInstance3D instance)
            {
                ApplyLodRange(instance, 0.0f, 160.0f);
            }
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
            "bf109-g6" => 9.07f,
            "bf109-k4" => 9.02f,
            "ju88-a4" => 14.36f,
            "c47" => 19.43f,
            "b26b" => 17.726f,
            "b25j" => 16.13f,
            "a20g" => 14.655f,
            "b17g" => 22.78f,
            "b24j" => 20.47f,
            "lancaster-b1" => 21.18f,
            "halifax-b3" => 21.82f,
            "mosquito-fb6" => 12.47f,
            "he111-h16" => 16.40f,
            "bf110-g4" => 13.05f,
            "ju52-3m" => 18.88f,
            "p51d-25" => 9.83f,
            "fw190-a8" => 9.00f,
            "fw190-d9" => 10.20f,
            "p47d-25" => 11.00f,
            "typhoon-1b" => 9.732f,
            "tempest-v" => 10.26f,
            "spitfire-mk14" => 9.96f,
            "ar234-b2" => 12.64f,
            "me262-a1a" => 10.535f,
            "p38j" => 11.53f,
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
        };
        AddChild(_imposter);
    }

    private static float GetPropellerRadius(string aircraftId) => aircraftId switch
    {
        "bf109-g6" => 1.54f,
        "bf109-k4" => 1.52f,
        "ju88-a4" => 1.70f,
        "c47" => 1.7525f,
        "b26b" => 2.055f,
        "b25j" => 1.92f,
        "a20g" => 1.755f,
        "b17g" => 1.765f,
        "b24j" => 1.765f,
        "lancaster-b1" => 1.98f,
        "halifax-b3" => 1.98f,
        "mosquito-fb6" => 1.905f,
        "he111-h16" => 1.75f,
        "bf110-g4" => 1.70f,
        "ju52-3m" => 1.45f,
        "p51d-25" => 1.70f,
        "fw190-a8" => 1.65f,
        "fw190-d9" => 1.75f,
        "p47d-25" => 1.855f,
        "typhoon-1b" => 2.135f,
        "tempest-v" => 2.135f,
        "spitfire-mk14" => 1.59f,
        "spitfire-mk9" => 1.642f,
        "ar234-b2" => 0.0f,
        "me262-a1a" => 0.0f,
        "p38j" => 1.755f,
        _ => 1.65f,
    };

    private Vector3 GetLocalPositionInVisual(Node3D node)
    {
        Transform3D xform = node.Transform;
        Node? parent = node.GetParent();
        while (parent is Node3D p3d && p3d != this)
        {
            xform = p3d.Transform * xform;
            parent = p3d.GetParent();
        }
        return xform.Origin;
    }

    private FleetCombatFxModel.AirframeFxBounds ComputeOrGetFxBounds()
    {
        if (s_fxBoundsCache.TryGetValue(_aircraftId, out FleetCombatFxModel.AirframeFxBounds cached))
        {
            return cached;
        }

        if (_model is null)
        {
            return default;
        }

        float minX = float.PositiveInfinity, maxX = float.NegativeInfinity;
        float minY = float.PositiveInfinity, maxY = float.NegativeInfinity;
        float minZ = float.PositiveInfinity, maxZ = float.NegativeInfinity;
        float tipX = 0.0f, tipY = 0.0f, tipZ = 0.0f;

        void Walk(Node3D node, Transform3D parentXform)
        {
            string nName = node.Name.ToString();
            if (nName.StartsWith("PropDisc_", StringComparison.Ordinal)
                || nName.StartsWith("Gear", StringComparison.Ordinal)
                || nName.StartsWith("Needle", StringComparison.Ordinal)
                || nName.Equals("CockpitInterior", StringComparison.Ordinal))
            {
                return;
            }

            Transform3D cur = parentXform * node.Transform;
            if (node is MeshInstance3D mi && mi.Mesh is Mesh mesh)
            {
                int surfCount = mesh.GetSurfaceCount();
                for (int s = 0; s < surfCount; s++)
                {
                    Godot.Collections.Array arrays = mesh.SurfaceGetArrays(s);
                    if (arrays.Count <= (int)Mesh.ArrayType.Vertex) continue;
                    Vector3[] verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    for (int v = 0; v < verts.Length; v++)
                    {
                        Vector3 w = cur * verts[v];
                        if (w.X < minX) minX = w.X;
                        if (w.X > maxX) maxX = w.X;
                        if (w.Y < minY) minY = w.Y;
                        if (w.Y > maxY) maxY = w.Y;
                        if (w.Z < minZ) minZ = w.Z;
                        if (w.Z > maxZ) maxZ = w.Z;

                        if (w.X > tipX + 0.06f)
                        {
                            tipX = w.X;
                            tipY = w.Y;
                            tipZ = w.Z;
                        }
                        else if (w.X >= tipX - 0.06f && w.Z > tipZ)
                        {
                            tipX = MathF.Max(tipX, w.X);
                            tipY = w.Y;
                            tipZ = w.Z;
                        }
                    }
                }
            }

            foreach (Node child in node.GetChildren())
            {
                if (child is Node3D c3d)
                {
                    Walk(c3d, cur);
                }
            }
        }

        Walk(_model, Transform3D.Identity);
        if (!float.IsFinite(minX) || tipX <= 0.5f)
        {
            return default;
        }

        var measured = new FleetCombatFxModel.AirframeFxBounds(
            minX, maxX, minY, maxY, minZ, maxZ, tipX, tipY, tipZ);
        s_fxBoundsCache[_aircraftId] = measured;
        return measured;
    }

    private static float MeasurePropellerBladeRadius(Node3D propeller)
    {
        float maxR = 0.0f;
        foreach (Node child in propeller.GetChildren())
        {
            if (child is not MeshInstance3D mi || mi.Mesh is not Mesh mesh)
            {
                continue;
            }
            if (!FleetExhaustAndPropModel.IsPropellerBladeNodeName(mi.Name))
            {
                continue;
            }
            Transform3D xform = mi.Transform;
            int surfCount = mesh.GetSurfaceCount();
            for (int s = 0; s < surfCount; s++)
            {
                Godot.Collections.Array arrays = mesh.SurfaceGetArrays(s);
                if (arrays.Count <= (int)Mesh.ArrayType.Vertex)
                {
                    continue;
                }
                Vector3[] verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                for (int v = 0; v < verts.Length; v++)
                {
                    Vector3 p = xform * verts[v];
                    float r = Mathf.Sqrt(p.X * p.X + p.Y * p.Y);
                    if (r > maxR)
                    {
                        maxR = r;
                    }
                }
            }
        }
        return maxR;
    }

    private void BuildPropDisc()
    {
        if (_isJet)
        {
            return;
        }
        float radius = GetPropellerRadius(_aircraftId);

        if (_useShowcasePropBlur && _propBlurProfile.Enabled)
        {
            float measured = _aircraftId == "spitfire-mk9" || _propellers.Count == 0
                ? 0.0f
                : MeasurePropellerBladeRadius(_propellers[0]);
            float discRadius = FleetExhaustAndPropModel.ResolveDiscRadius(_aircraftId, measured);
            if (discRadius > 0.0f)
            {
                BuildShowcasePropDisc(discRadius);
                return;
            }
        }

        foreach (Node3D propeller in _propellers)
        {
            var disc = new MeshInstance3D
            {
                Name = $"PropDisc_{propeller.Name}",
                Mesh = new CylinderMesh
                {
                    TopRadius = radius,
                    BottomRadius = radius,
                    Height = 0.01f,
                    RadialSegments = 32,
                },
                Position = propeller.Position,
                RotationDegrees = new Vector3(90.0f, 0.0f, 0.0f),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = false,
            };
            disc.MaterialOverride = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.10f, 0.10f, 0.10f, 0.09f),
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            };
            _model?.AddChild(disc);
            _propDiscs.Add(disc);
        }
    }

    private void BuildShowcasePropDisc(float radius)
    {
        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_prop_blur.gdshader");
        if (shader is null)
        {
            GD.PushWarning("[art] spitfire_prop_blur.gdshader missing; falling back to default prop disc");
            _useShowcasePropBlur = false;
            BuildPropDisc();
            return;
        }

        ArrayMesh discMesh = BuildShowcasePropBlurMesh(radius);
        bool isSpitfire = _aircraftId == "spitfire-mk9";
        Vector3 bladeZOffset = new(0.0f, 0.0f, _propBlurProfile.BladeZOffsetM);

        for (int i = 0; i < _propellers.Count; i++)
        {
            Node3D propeller = _propellers[i];
            float initialPhase = FleetExhaustAndPropModel.GetInitialPhaseRad(_aircraftId, i);
            var material = new ShaderMaterial
            {
                Shader = shader,
                RenderPriority = 2,
            };
            material.SetShaderParameter(PropBlurRpmNorm, 0.0f);
            material.SetShaderParameter(PropBlurSpinPhase, initialPhase);
            material.SetShaderParameter(PropBlurCockpitView, _cockpitView ? 1.0f : 0.0f);
            if (!isSpitfire)
            {
                material.SetShaderParameter(PropBlurBladeCount, (float)_propBlurProfile.BladeCount);
                material.SetShaderParameter(PropBlurInnerRadius, _propBlurProfile.InnerRadiusFrac);
                material.SetShaderParameter(PropBlurBladeColor, new Vector3(
                    _propBlurProfile.BladeColor.R,
                    _propBlurProfile.BladeColor.G,
                    _propBlurProfile.BladeColor.B));
                material.SetShaderParameter(PropBlurTipColor, new Vector3(
                    _propBlurProfile.TipColor.R,
                    _propBlurProfile.TipColor.G,
                    _propBlurProfile.TipColor.B));
                material.SetShaderParameter(PropBlurTipBandStrength, _propBlurProfile.TipBandStrength);
            }

            var disc = new MeshInstance3D
            {
                Name = $"PropDisc_{propeller.Name}",
                Mesh = discMesh,
                Position = propeller.Position + bladeZOffset,
                RotationDegrees = Vector3.Zero,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = false,
                MaterialOverride = material,
            };
            _model?.AddChild(disc);
            _propDiscs.Add(disc);
            _propBlurMaterials.Add(material);
            _propBlurPhases.Add(initialPhase);
        }
    }

    private static ArrayMesh BuildShowcasePropBlurMesh(float radius)
    {
        // Three parallel XY quads spanning the Rotol blade's swept axial thickness
        // so the prop blur has depth at oblique/profile angles without extra draw calls.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        float[] zOffsets = { -0.042f, 0.0f, 0.042f };
        float[] sliceIds = { 0.0f, 0.5f, 1.0f };
        for (int s = 0; s < zOffsets.Length; s++)
        {
            float z = zOffsets[s];
            var col = new Color(sliceIds[s], 0.0f, 0.0f, 1.0f);
            var n = new Vector3(0.0f, 0.0f, -1.0f);

            Vector3 v0 = new(-radius, -radius, z);
            Vector3 v1 = new(radius, -radius, z);
            Vector3 v2 = new(radius, radius, z);
            Vector3 v3 = new(-radius, radius, z);

            Vector2 uv0 = new(0.0f, 0.0f);
            Vector2 uv1 = new(1.0f, 0.0f);
            Vector2 uv2 = new(1.0f, 1.0f);
            Vector2 uv3 = new(0.0f, 1.0f);

            void Emit(Vector3 v, Vector2 uv)
            {
                st.SetNormal(n);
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
        return st.Commit();
    }

    private void BuildShowcaseExhaust()
    {
        if (!_useShowcaseExhaust || !_exhaustProfile.Enabled)
        {
            return;
        }

        Span<FleetExhaustAndPropModel.Vec3F> propPositions = stackalloc FleetExhaustAndPropModel.Vec3F[FleetExhaustAndPropModel.MaxEngines];
        int propCount = Math.Min(_propellers.Count, FleetExhaustAndPropModel.MaxEngines);
        for (int i = 0; i < propCount; i++)
        {
            Vector3 p = GetLocalPositionInVisual(_propellers[i]);
            propPositions[i] = new FleetExhaustAndPropModel.Vec3F(p.X, p.Y, p.Z);
        }

        Span<FleetExhaustAndPropModel.ExhaustEmitter> emitters =
            stackalloc FleetExhaustAndPropModel.ExhaustEmitter[FleetExhaustAndPropModel.MaxEmittersPerAircraft];
        int emitterCount = FleetExhaustAndPropModel.GenerateExhaustEmitters(
            _aircraftId, propPositions[..propCount], emitters);
        if (emitterCount <= 0)
        {
            return;
        }

        bool isSpitfire = _aircraftId == "spitfire-mk9";
        ReadOnlySpan<FleetExhaustAndPropModel.ExhaustEmitter> activeEmitters = emitters[..emitterCount];

        Shader? plumeShader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_exhaust.gdshader");
        if (plumeShader is not null)
        {
            _exhaustPlumeMaterial = new ShaderMaterial
            {
                Shader = plumeShader,
                RenderPriority = 1,
            };
            _exhaustPlumeMaterial.SetShaderParameter(ExhaustPowerNorm, 0.0f);
            _exhaustPlumeMaterial.SetShaderParameter(ExhaustDuskFactor, 0.0f);
            _exhaustPlumeMaterial.SetShaderParameter(ExhaustTimeParam, 0.0f);
            if (!isSpitfire)
            {
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustFlameCoreColor, new Vector3(
                    _exhaustProfile.FlameCoreColor.R,
                    _exhaustProfile.FlameCoreColor.G,
                    _exhaustProfile.FlameCoreColor.B));
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustFlameTipColor, new Vector3(
                    _exhaustProfile.FlameTipColor.R,
                    _exhaustProfile.FlameTipColor.G,
                    _exhaustProfile.FlameTipColor.B));
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustFlameIntensity, _exhaustProfile.FlameIntensity);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustShimmerIntensity, _exhaustProfile.ShimmerIntensity);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustJetMode, _exhaustProfile.IsJet ? 1.0f : 0.0f);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustEnginePowers, Vector4.Zero);
            }

            _exhaustPlumes = new MeshInstance3D
            {
                Name = isSpitfire ? "SpitfireExhaustPlumes" : "ShowcaseExhaustPlumes",
                Mesh = BuildShowcaseExhaustPlumeMesh(activeEmitters, _exhaustProfile.IsJet),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                MaterialOverride = _exhaustPlumeMaterial,
                Visible = false,
            };
            ApplyLodRange(_exhaustPlumes, 0.0f, 160.0f);
            AddChild(_exhaustPlumes);
        }

        Shader? smokeShader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_exhaust_smoke.gdshader");
        if (smokeShader is not null)
        {
            _exhaustSmokeMaterial = new ShaderMaterial
            {
                Shader = smokeShader,
                RenderPriority = 0,
            };
            _exhaustSmokeMaterial.SetShaderParameter(SmokeAgeParam, 1.0f);
            if (!isSpitfire)
            {
                _exhaustSmokeMaterial.SetShaderParameter(SmokeLateralDriftScale, _exhaustProfile.SmokeLateralDriftScale);
                _exhaustSmokeMaterial.SetShaderParameter(SmokeTintDark, new Vector3(
                    _exhaustProfile.SmokeTintDark.R,
                    _exhaustProfile.SmokeTintDark.G,
                    _exhaustProfile.SmokeTintDark.B));
                _exhaustSmokeMaterial.SetShaderParameter(SmokeTintLight, new Vector3(
                    _exhaustProfile.SmokeTintLight.R,
                    _exhaustProfile.SmokeTintLight.G,
                    _exhaustProfile.SmokeTintLight.B));
                _exhaustSmokeMaterial.SetShaderParameter(SmokeEngineAges, Vector4.One);
            }

            _exhaustSmoke = new MeshInstance3D
            {
                Name = isSpitfire ? "SpitfireStartupSmoke" : "ShowcaseStartupSmoke",
                Mesh = BuildShowcaseStartupSmokeMesh(activeEmitters, isSpitfire),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                MaterialOverride = _exhaustSmokeMaterial,
                Visible = false,
            };
            ApplyLodRange(_exhaustSmoke, 0.0f, 160.0f);
            AddChild(_exhaustSmoke);
        }
    }

    private static ArrayMesh BuildShowcaseExhaustPlumeMesh(
        ReadOnlySpan<FleetExhaustAndPropModel.ExhaustEmitter> emitters,
        bool isJet)
    {
        // Two crossed longitudinal quads per piston stub (three at 0/60/120 deg for axial
        // turbojet nozzles so the cylindrical plume reads smoothly from all angles), 1 draw call.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        int planeCount = isJet ? 3 : 2;

        for (int i = 0; i < emitters.Length; i++)
        {
            FleetExhaustAndPropModel.ExhaustEmitter e = emitters[i];
            Vector3 origin = new(e.Position.X, e.Position.Y, e.Position.Z);
            Vector3 dir = new Vector3(e.Direction.X, e.Direction.Y, e.Direction.Z).Normalized();
            Vector3 tip = origin + dir * e.PlumeLengthM;
            Vector3 up = new(0.0f, 1.0f, 0.0f);
            Vector3 right = dir.Cross(up).Normalized();
            Vector3 orthoUp = right.Cross(dir).Normalized();

            float sideEncoded = e.SideSign < -0.25f ? 0.0f : (e.SideSign > 0.25f ? 1.0f : 0.5f);
            float engEncoded = e.EngineIndex / 3.0f;
            Color col = new(e.PhaseSeed, sideEncoded, engEncoded, 1.0f);

            for (int p = 0; p < planeCount; p++)
            {
                float ang = isJet
                    ? p * (Mathf.Pi / 3.0f)
                    : (p == 0 ? 0.62f : -0.95f);
                Vector3 wAxis = right * Mathf.Cos(ang) + orthoUp * Mathf.Sin(ang);
                Vector3 nrm = dir.Cross(wAxis).Normalized();

                Vector3 v0 = origin - wAxis * e.StartHalfWidthM;
                Vector3 v1 = origin + wAxis * e.StartHalfWidthM;
                Vector3 v2 = tip + wAxis * e.EndHalfWidthM;
                Vector3 v3 = tip - wAxis * e.EndHalfWidthM;

                void Emit(Vector3 v, Vector2 uv)
                {
                    st.SetNormal(nrm);
                    st.SetColor(col);
                    st.SetUV(uv);
                    st.AddVertex(v);
                }

                Emit(v0, new Vector2(0.0f, 0.0f));
                Emit(v1, new Vector2(0.0f, 1.0f));
                Emit(v2, new Vector2(1.0f, 1.0f));
                Emit(v0, new Vector2(0.0f, 0.0f));
                Emit(v2, new Vector2(1.0f, 1.0f));
                Emit(v3, new Vector2(1.0f, 0.0f));
            }
        }
        return st.Commit();
    }

    private static ArrayMesh BuildShowcaseStartupSmokeMesh(
        ReadOnlySpan<FleetExhaustAndPropModel.ExhaustEmitter> emitters,
        bool isSpitfire)
    {
        // Two crossed volumetric puff quads per emitter (1 draw call).
        // Vertex stores anchor; Normal stores local unit quad corner offset expanded in vertex().
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        Vector3 u0 = new(0.0f, 0.0f, 1.0f);
        Vector3 v0Axis = new(0.0f, 1.0f, 0.0f);
        Vector3 u1 = new(0.707f, 0.0f, 0.707f);
        Vector3 v1Axis = new Vector3(-0.35f, 0.90f, 0.26f).Normalized();

        for (int i = 0; i < emitters.Length; i++)
        {
            FleetExhaustAndPropModel.ExhaustEmitter e = emitters[i];
            Vector3 anchor = isSpitfire
                ? new Vector3(e.Position.X + e.SideSign * 0.015f, e.Position.Y, e.Position.Z + 0.015f)
                : new Vector3(e.Position.X + e.SideSign * 0.015f, e.Position.Y, e.Position.Z + 0.025f);
            float seed = (i * 0.618f) % 1.0f;
            float sideEncoded = e.SideSign < -0.25f ? 0.0f : (e.SideSign > 0.25f ? 1.0f : 0.5f);
            float engEncoded = e.EngineIndex / 3.0f;
            Color col = new(seed, sideEncoded, engEncoded, isSpitfire ? 1.0f : e.SmokeScale);

            for (int b = 0; b < 2; b++)
            {
                Vector3 u = b == 0 ? u0 : u1;
                Vector3 v = b == 0 ? v0Axis : v1Axis;
                Vector3 o0 = (-u - v).Normalized();
                Vector3 o1 = (u - v).Normalized();
                Vector3 o2 = (u + v).Normalized();
                Vector3 o3 = (-u + v).Normalized();

                void Emit(Vector3 offset, Vector2 uv)
                {
                    st.SetNormal(offset);
                    st.SetColor(col);
                    st.SetUV(uv);
                    st.AddVertex(anchor);
                }

                Emit(o0, new Vector2(0.0f, 0.0f));
                Emit(o1, new Vector2(1.0f, 0.0f));
                Emit(o2, new Vector2(1.0f, 1.0f));
                Emit(o0, new Vector2(0.0f, 0.0f));
                Emit(o2, new Vector2(1.0f, 1.0f));
                Emit(o3, new Vector2(0.0f, 1.0f));
            }
        }
        return st.Commit();
    }

    private void UpdateShowcaseExhaust(
        double rpm0, double rpm1, double rpm2, double rpm3,
        double gearPosition, double delta)
    {
        if (!_useShowcaseExhaust || !_exhaustProfile.Enabled)
        {
            return;
        }

        if (!_sceneSunLookedUp)
        {
            _sceneSunLookedUp = true;
            Node? parent = GetParent();
            if (parent is not null)
            {
                int childCount = parent.GetChildCount();
                for (int c = 0; c < childCount; c++)
                {
                    if (parent.GetChild(c) is DirectionalLight3D light)
                    {
                        _sceneSun = light;
                        break;
                    }
                }
            }
        }

        float sunSin = _sceneSun is not null
            ? _sceneSun.GlobalTransform.Basis.Z.Y
            : SkyAtmosphereModel.CurrentSunDirection.Y;
        int engineCount = _propellers.Count > 0 ? _propellers.Count : _exhaustProfile.ExpectedEngineCount;
        FleetExhaustAndPropModel.ExhaustFrameOutput output = FleetExhaustAndPropModel.StepExhaust(
            _aircraftId,
            in _exhaustProfile,
            ref _exhaustState,
            rpm0, rpm1, rpm2, rpm3,
            engineCount,
            gearPosition,
            sunSin,
            delta);

        bool isSpitfire = _aircraftId == "spitfire-mk9";

        if (_exhaustPlumes is not null && _exhaustPlumeMaterial is not null)
        {
            _exhaustPlumes.Visible = output.AnyPlumeVisible;
            if (output.AnyPlumeVisible)
            {
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustPowerNorm, output.PrimaryPowerNorm);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustDuskFactor, output.DuskFactor);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustTimeParam, output.ExhaustTime);
                if (!isSpitfire)
                {
                    _exhaustPlumeMaterial.SetShaderParameter(ExhaustEnginePowers,
                        new Vector4(output.Power0, output.Power1, output.Power2, output.Power3));
                }
            }
        }

        if (_exhaustSmoke is not null && _exhaustSmokeMaterial is not null)
        {
            if (output.AnySmokeVisible)
            {
                _exhaustSmoke.Visible = true;
                _exhaustSmokeMaterial.SetShaderParameter(SmokeAgeParam, output.PrimarySmokeAge);
                if (!isSpitfire)
                {
                    _exhaustSmokeMaterial.SetShaderParameter(SmokeEngineAges,
                        new Vector4(output.SmokeAge0, output.SmokeAge1, output.SmokeAge2, output.SmokeAge3));
                }
            }
            else if (_exhaustSmoke.Visible)
            {
                _exhaustSmoke.Visible = false;
            }
        }
    }

    private void BuildNavAndLandingLights(FleetCombatFxModel.AirframeFxBounds fxBounds)
    {
        _navAnchors = ResolveOrCacheNavAnchors(fxBounds);
        _navAnchorsReady = true;

        s_navBulbMaterial ??= new StandardMaterial3D
        {
            VertexColorUseAsAlbedo = true,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            AlbedoColor = Colors.White,
        };

        _navBulbs = new MeshInstance3D
        {
            Name = "AircraftNavBulbs",
            Mesh = BuildNavLightBulbsMesh(in _navAnchors),
            MaterialOverride = s_navBulbMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            VisibilityRangeEnd = 450.0f,
            Visible = false,
        };
        AddChild(_navBulbs);

        Shader? flareShader = ResourceLoader.Load<Shader>("res://assets/shaders/airfield_flare.gdshader");
        if (flareShader is null)
        {
            return;
        }

        EnsureNavHaloQuadMesh();

        var haloMulti = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = 3,
            Mesh = s_navHaloQuadMesh,
        };

        var portPos = new Vector3(_navAnchors.PortPosition.X, _navAnchors.PortPosition.Y, _navAnchors.PortPosition.Z);
        var stbdPos = new Vector3(_navAnchors.StarboardPosition.X, _navAnchors.StarboardPosition.Y, _navAnchors.StarboardPosition.Z);
        var tailPos = new Vector3(_navAnchors.TailPosition.X, _navAnchors.TailPosition.Y, _navAnchors.TailPosition.Z);

        haloMulti.SetInstanceTransform(0, new Transform3D(Basis.Identity, portPos));
        haloMulti.SetInstanceColor(0, new Color(
            FleetExhaustAndPropModel.NavPortRedColor.R,
            FleetExhaustAndPropModel.NavPortRedColor.G,
            FleetExhaustAndPropModel.NavPortRedColor.B, 1.0f));
        haloMulti.SetInstanceCustomData(0, new Color(_navAnchors.HaloDiameterM, 0.25f, 0.13f, 1.35f));

        haloMulti.SetInstanceTransform(1, new Transform3D(Basis.Identity, stbdPos));
        haloMulti.SetInstanceColor(1, new Color(
            FleetExhaustAndPropModel.NavStarboardGreenColor.R,
            FleetExhaustAndPropModel.NavStarboardGreenColor.G,
            FleetExhaustAndPropModel.NavStarboardGreenColor.B, 1.0f));
        haloMulti.SetInstanceCustomData(1, new Color(_navAnchors.HaloDiameterM, 0.25f, 0.47f, 1.35f));

        haloMulti.SetInstanceTransform(2, new Transform3D(Basis.Identity, tailPos));
        haloMulti.SetInstanceColor(2, new Color(
            FleetExhaustAndPropModel.NavTailWhiteColor.R,
            FleetExhaustAndPropModel.NavTailWhiteColor.G,
            FleetExhaustAndPropModel.NavTailWhiteColor.B, 1.0f));
        haloMulti.SetInstanceCustomData(2, new Color(_navAnchors.HaloDiameterM * 0.72f, 0.25f, 0.79f, 1.00f));

        _navHaloMaterial = new ShaderMaterial
        {
            Shader = flareShader,
            RenderPriority = 3,
        };
        _navHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
        _navHaloMaterial.SetShaderParameter(NavParamFlareTime, 0.0f);
        _navHaloMaterial.SetShaderParameter(NavParamDistanceScaleGain, 0.0034f);
        _navHaloMaterial.SetShaderParameter(NavParamMaxDistanceBoostM, 2.8f);
        _navHaloMaterial.SetShaderParameter(NavParamDistanceAttenuation, 0.00018f);
        _navHaloMaterial.SetShaderParameter(NavParamDirectionalForward, 0.0f);

        _navHalos = new MultiMeshInstance3D
        {
            Name = "AircraftNavHalos",
            Multimesh = haloMulti,
            MaterialOverride = _navHaloMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            VisibilityRangeEnd = 5500.0f,
            VisibilityRangeEndMargin = 300.0f,
            VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
            ExtraCullMargin = 4.0f,
            Visible = false,
        };
        AddChild(_navHalos);
    }

    private FleetExhaustAndPropModel.NavLightAnchors ResolveOrCacheNavAnchors(
        FleetCombatFxModel.AirframeFxBounds fxBounds)
    {
        if (s_navAnchorsCache.TryGetValue(_aircraftId, out FleetExhaustAndPropModel.NavLightAnchors cached))
        {
            return cached;
        }

        FleetExhaustAndPropModel.Vec3F? measuredPort = null;
        FleetExhaustAndPropModel.Vec3F? measuredStbd = null;
        FleetExhaustAndPropModel.Vec3F? measuredTail = null;
        FleetExhaustAndPropModel.Vec3F? measuredLanding = null;

        if (_model is not null)
        {
            Vector3 portSum = Vector3.Zero; int portCount = 0;
            Vector3 stbdSum = Vector3.Zero; int stbdCount = 0;
            Vector3 tailSum = Vector3.Zero; int tailCount = 0;
            Vector3 landSum = Vector3.Zero; int landCount = 0;

            void AccumulateSurface(Mesh mesh, int surfIdx, Transform3D xform, ref Vector3 sum, ref int count,
                bool filterTailAft = false, bool filterLandingFwd = false)
            {
                Godot.Collections.Array arrays = mesh.SurfaceGetArrays(surfIdx);
                if (arrays.Count <= (int)Mesh.ArrayType.Vertex)
                {
                    return;
                }
                Vector3[] verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                for (int v = 0; v < verts.Length; v++)
                {
                    Vector3 w = xform * verts[v];
                    if (filterTailAft && (w.Z <= 2.0f || MathF.Abs(w.X) >= 1.2f))
                    {
                        continue;
                    }
                    if (filterLandingFwd && w.Z >= 1.5f)
                    {
                        continue;
                    }
                    sum += w;
                    count++;
                }
            }

            void WalkLensNodes(Node3D node, Transform3D parentXform)
            {
                Transform3D cur = parentXform * node.Transform;
                string name = node.Name.ToString();

                if (name.Equals("NavLensPort", StringComparison.OrdinalIgnoreCase))
                {
                    measuredPort = new FleetExhaustAndPropModel.Vec3F(cur.Origin.X, cur.Origin.Y, cur.Origin.Z);
                }
                else if (name.Equals("NavLensStbd", StringComparison.OrdinalIgnoreCase))
                {
                    measuredStbd = new FleetExhaustAndPropModel.Vec3F(cur.Origin.X, cur.Origin.Y, cur.Origin.Z);
                }
                else if (name.Equals("NavLensTail", StringComparison.OrdinalIgnoreCase))
                {
                    measuredTail = new FleetExhaustAndPropModel.Vec3F(cur.Origin.X, cur.Origin.Y, cur.Origin.Z);
                }

                if (node is MeshInstance3D mi && mi.Mesh is Mesh mesh)
                {
                    int surfCount = mesh.GetSurfaceCount();
                    for (int s = 0; s < surfCount; s++)
                    {
                        string? matName = (mi.GetActiveMaterial(s) ?? mesh.SurfaceGetMaterial(s))?.ResourceName;
                        if (string.Equals(matName, "port_lens", StringComparison.OrdinalIgnoreCase)
                            || name.Equals("ExteriorPortLens", StringComparison.OrdinalIgnoreCase))
                        {
                            AccumulateSurface(mesh, s, cur, ref portSum, ref portCount);
                        }
                        else if (string.Equals(matName, "starboard_lens", StringComparison.OrdinalIgnoreCase)
                            || name.Equals("ExteriorStarboardLens", StringComparison.OrdinalIgnoreCase))
                        {
                            AccumulateSurface(mesh, s, cur, ref stbdSum, ref stbdCount);
                        }
                        else if (string.Equals(matName, "tail_lens", StringComparison.OrdinalIgnoreCase)
                            || name.Equals("ExteriorTailLens", StringComparison.OrdinalIgnoreCase)
                            || name.Equals("NavLightTail", StringComparison.OrdinalIgnoreCase))
                        {
                            AccumulateSurface(mesh, s, cur, ref tailSum, ref tailCount, filterTailAft: true);
                            AccumulateSurface(mesh, s, cur, ref landSum, ref landCount, filterLandingFwd: true);
                        }
                    }
                }

                foreach (Node child in node.GetChildren())
                {
                    if (child is Node3D c3d)
                    {
                        WalkLensNodes(c3d, cur);
                    }
                }
            }

            WalkLensNodes(_model, Transform3D.Identity);

            if (measuredPort is null && portCount > 0)
            {
                Vector3 c = portSum / portCount;
                measuredPort = new FleetExhaustAndPropModel.Vec3F(c.X, c.Y, c.Z);
            }
            if (measuredStbd is null && stbdCount > 0)
            {
                Vector3 c = stbdSum / stbdCount;
                measuredStbd = new FleetExhaustAndPropModel.Vec3F(c.X, c.Y, c.Z);
            }
            if (measuredTail is null && tailCount > 0)
            {
                Vector3 c = tailSum / tailCount;
                measuredTail = new FleetExhaustAndPropModel.Vec3F(c.X, c.Y, c.Z);
            }
            if (landCount > 0)
            {
                Vector3 c = landSum / landCount;
                measuredLanding = new FleetExhaustAndPropModel.Vec3F(c.X, c.Y, c.Z);
            }
        }

        FleetExhaustAndPropModel.NavLightAnchors resolved = FleetExhaustAndPropModel.ResolveNavLightAnchors(
            _aircraftId,
            measuredPort,
            measuredStbd,
            measuredTail,
            measuredLanding,
            boundsWingtipX: fxBounds.WingtipX,
            boundsWingtipY: fxBounds.WingtipY,
            boundsWingtipZ: fxBounds.WingtipZ,
            boundsTailY: fxBounds.MaxY * 0.35f,
            boundsMaxZ: fxBounds.MaxZ,
            boundsMinZ: fxBounds.MinZ);
        s_navAnchorsCache[_aircraftId] = resolved;
        return resolved;
    }

    private void EnsureLandingLightNodes()
    {
        if (_landingSpotLight is not null || !_navAnchorsReady)
        {
            return;
        }

        var pos = new Vector3(
            _navAnchors.LandingLightPosition.X,
            _navAnchors.LandingLightPosition.Y,
            _navAnchors.LandingLightPosition.Z);

        _landingSpotLight = new SpotLight3D
        {
            Name = "AircraftLandingSpotLight",
            Position = pos,
            RotationDegrees = new Vector3(_navAnchors.LandingLightPitchDeg, 0.0f, 0.0f),
            LightColor = new Color(
                FleetExhaustAndPropModel.LandingLightWarmWhiteColor.R,
                FleetExhaustAndPropModel.LandingLightWarmWhiteColor.G,
                FleetExhaustAndPropModel.LandingLightWarmWhiteColor.B),
            LightEnergy = 0.0f,
            SpotRange = _navAnchors.LandingLightRangeM,
            SpotAttenuation = 1.05f,
            SpotAngle = _navAnchors.LandingLightAngleDeg,
            SpotAngleAttenuation = 1.45f,
            ShadowEnabled = false,
            Visible = false,
        };
        AddChild(_landingSpotLight);

        Shader? flareShader = ResourceLoader.Load<Shader>("res://assets/shaders/airfield_flare.gdshader");
        if (flareShader is null)
        {
            return;
        }

        EnsureNavHaloQuadMesh();

        var lensMulti = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = 1,
            Mesh = s_navHaloQuadMesh,
        };
        lensMulti.SetInstanceTransform(0, new Transform3D(Basis.Identity, pos + new Vector3(0.0f, 0.0f, -0.06f)));
        lensMulti.SetInstanceColor(0, new Color(
            FleetExhaustAndPropModel.LandingLightWarmWhiteColor.R,
            FleetExhaustAndPropModel.LandingLightWarmWhiteColor.G,
            FleetExhaustAndPropModel.LandingLightWarmWhiteColor.B, 1.0f));
        lensMulti.SetInstanceCustomData(0, new Color(_navAnchors.HaloDiameterM * 1.45f, 0.25f, 0.31f, 1.75f));

        _landingHaloMaterial = new ShaderMaterial
        {
            Shader = flareShader,
            RenderPriority = 3,
        };
        _landingHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
        _landingHaloMaterial.SetShaderParameter(NavParamFlareTime, 0.0f);
        _landingHaloMaterial.SetShaderParameter(NavParamDistanceScaleGain, 0.0040f);
        _landingHaloMaterial.SetShaderParameter(NavParamMaxDistanceBoostM, 3.6f);
        _landingHaloMaterial.SetShaderParameter(NavParamDistanceAttenuation, 0.00016f);
        _landingHaloMaterial.SetShaderParameter(NavParamDirectionalForward, 1.0f);

        _landingLensHalo = new MultiMeshInstance3D
        {
            Name = "AircraftLandingLensHalo",
            Multimesh = lensMulti,
            MaterialOverride = _landingHaloMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            VisibilityRangeEnd = 4500.0f,
            ExtraCullMargin = 4.0f,
            Visible = false,
        };
        AddChild(_landingLensHalo);
    }

    private void UpdateNavAndLandingLights(double gearPosition, double delta)
    {
        if (!_navAnchorsReady)
        {
            return;
        }

        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        FleetExhaustAndPropModel.NavAndLandingLightState state =
            FleetExhaustAndPropModel.EvaluateNavAndLandingLights(sunElev, gearPosition, _isPlayerAircraft);

        if (!state.NavVisible && !state.LandingLightVisible)
        {
            if (_lastNavIntensity != 0.0f || _lastLandingFactor != 0.0f)
            {
                _lastNavIntensity = 0.0f;
                _lastLandingFactor = 0.0f;
                if (_navBulbs is not null) _navBulbs.Visible = false;
                if (_navHalos is not null) _navHalos.Visible = false;
                if (_navHaloMaterial is not null) _navHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
                if (_landingSpotLight is not null)
                {
                    _landingSpotLight.Visible = false;
                    _landingSpotLight.LightEnergy = 0.0f;
                }
                if (_landingLensHalo is not null) _landingLensHalo.Visible = false;
                if (_landingHaloMaterial is not null) _landingHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
            }
            return;
        }

        _navLightTime = (_navLightTime + (float)delta) % 1000.0f;

        if (state.NavVisible)
        {
            if (_navBulbs is not null && !_navBulbs.Visible) _navBulbs.Visible = true;
            if (_navHalos is not null && !_navHalos.Visible) _navHalos.Visible = true;
            if (_navHaloMaterial is not null)
            {
                _navHaloMaterial.SetShaderParameter(NavParamFlareTime, _navLightTime);
                if (MathF.Abs(state.NavIntensity - _lastNavIntensity) > 1e-4f)
                {
                    _lastNavIntensity = state.NavIntensity;
                    _navHaloMaterial.SetShaderParameter(NavParamNightFactor, state.NavIntensity);
                }
            }
        }
        else if (_lastNavIntensity != 0.0f)
        {
            _lastNavIntensity = 0.0f;
            if (_navBulbs is not null) _navBulbs.Visible = false;
            if (_navHalos is not null) _navHalos.Visible = false;
            if (_navHaloMaterial is not null) _navHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
        }

        if (state.LandingLightVisible)
        {
            EnsureLandingLightNodes();
            if (_landingSpotLight is not null)
            {
                if (!_landingSpotLight.Visible) _landingSpotLight.Visible = true;
                if (MathF.Abs(state.LandingLightFactor - _lastLandingFactor) > 1e-4f)
                {
                    _landingSpotLight.LightEnergy = state.LandingSpotEnergy;
                }
            }
            if (_landingLensHalo is not null && !_landingLensHalo.Visible)
            {
                _landingLensHalo.Visible = true;
            }
            if (_landingHaloMaterial is not null)
            {
                _landingHaloMaterial.SetShaderParameter(NavParamFlareTime, _navLightTime);
                if (MathF.Abs(state.LandingLightFactor - _lastLandingFactor) > 1e-4f)
                {
                    _landingHaloMaterial.SetShaderParameter(NavParamNightFactor, state.LandingLightFactor);
                }
            }
            _lastLandingFactor = state.LandingLightFactor;
        }
        else if (_lastLandingFactor != 0.0f)
        {
            _lastLandingFactor = 0.0f;
            if (_landingSpotLight is not null)
            {
                _landingSpotLight.Visible = false;
                _landingSpotLight.LightEnergy = 0.0f;
            }
            if (_landingLensHalo is not null) _landingLensHalo.Visible = false;
            if (_landingHaloMaterial is not null) _landingHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
        }
    }

    private static void EnsureNavHaloQuadMesh()
    {
        if (s_navHaloQuadMesh is not null)
        {
            return;
        }

        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Vector3 n = new(0.0f, 0.0f, 1.0f);

        void Emit(float x, float y, float u, float v)
        {
            st.SetNormal(n);
            st.SetUV(new Vector2(u, v));
            st.AddVertex(new Vector3(x, y, 0.0f));
        }

        Emit(-0.5f, -0.5f, 0.0f, 1.0f);
        Emit(0.5f, -0.5f, 1.0f, 1.0f);
        Emit(0.5f, 0.5f, 1.0f, 0.0f);
        Emit(-0.5f, -0.5f, 0.0f, 1.0f);
        Emit(0.5f, 0.5f, 1.0f, 0.0f);
        Emit(-0.5f, 0.5f, 0.0f, 0.0f);

        s_navHaloQuadMesh = st.Commit();
    }

    private static ArrayMesh BuildNavLightBulbsMesh(in FleetExhaustAndPropModel.NavLightAnchors anchors)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        AddBulbSphere(st,
            new Vector3(anchors.PortPosition.X, anchors.PortPosition.Y, anchors.PortPosition.Z),
            anchors.BulbRadiusM,
            new Color(1.00f, 0.16f, 0.10f, 1.0f));
        AddBulbSphere(st,
            new Vector3(anchors.StarboardPosition.X, anchors.StarboardPosition.Y, anchors.StarboardPosition.Z),
            anchors.BulbRadiusM,
            new Color(0.16f, 1.00f, 0.42f, 1.0f));
        AddBulbSphere(st,
            new Vector3(anchors.TailPosition.X, anchors.TailPosition.Y, anchors.TailPosition.Z),
            anchors.BulbRadiusM * 0.88f,
            new Color(1.00f, 0.97f, 0.88f, 1.0f));

        return st.Commit();
    }

    private static void AddBulbSphere(SurfaceTool st, Vector3 center, float radius, Color color)
    {
        const int rings = 5;
        const int sectors = 8;
        for (int r = 0; r < rings; r++)
        {
            float phi0 = MathF.PI * r / rings;
            float phi1 = MathF.PI * (r + 1) / rings;
            float y0 = MathF.Cos(phi0), sr0 = MathF.Sin(phi0);
            float y1 = MathF.Cos(phi1), sr1 = MathF.Sin(phi1);

            for (int s = 0; s < sectors; s++)
            {
                float th0 = MathF.Tau * s / sectors;
                float th1 = MathF.Tau * (s + 1) / sectors;
                float c0 = MathF.Cos(th0), s0 = MathF.Sin(th0);
                float c1 = MathF.Cos(th1), s1 = MathF.Sin(th1);

                Vector3 n00 = new(sr0 * c0, y0, sr0 * s0);
                Vector3 n10 = new(sr1 * c0, y1, sr1 * s0);
                Vector3 n11 = new(sr1 * c1, y1, sr1 * s1);
                Vector3 n01 = new(sr0 * c1, y0, sr0 * s1);

                void Emit(Vector3 n)
                {
                    st.SetNormal(n);
                    st.SetColor(color);
                    st.AddVertex(center + n * radius);
                }

                Emit(n00);
                Emit(n10);
                Emit(n11);
                Emit(n00);
                Emit(n11);
                Emit(n01);
            }
        }
    }

    public Node3D GetSmokeAnchor() =>
        FindChild("DamageSmokeAnchor", true, false) as Node3D ?? this;

    public void UpdateFrom(AircraftSimulator sim, double delta, Controls controls = default,
        double? trueHeadingDegrees = null, DamageTarget? damageTarget = null, double relativeHumidity = 0.55)
    {
        double rpm0 = sim.EngineRpmAt(0);
        double rpm1 = sim.EngineCount > 1 ? sim.EngineRpmAt(1) : rpm0;
        double rpm2 = sim.EngineCount > 2 ? sim.EngineRpmAt(2) : rpm1;
        double rpm3 = sim.EngineCount > 3 ? sim.EngineRpmAt(3) : rpm2;
        if (_spitfireCombatFx is not null)
        {
            _spitfireCombatFx.UpdateFrom(sim, GlobalTransform, delta, damageTarget, relativeHumidity);
        }
        if (_wheelGroundFx is not null)
        {
            _wheelGroundFx.UpdateFrom(sim, GlobalTransform, delta, controls.Throttle);
        }
        if (!sim.AirframeDamage.IsIntact || _syncedDetachedMask != 0u || _debrisModel.ActiveCount > 0)
        {
            SyncAirframeDamage(
                sim.AirframeDamage,
                sim.State.Position,
                sim.State.Orientation,
                sim.State.VelocityEnu,
                delta);
        }
        UpdateEngines(rpm0, rpm1, rpm2, rpm3, sim.FlapPosition, sim.GearPosition, delta);
        if (_useShowcaseExterior)
        {
            double fwdSpeed = sim.State.Orientation.InverseRotate(sim.State.VelocityEnu).X;
            UpdateShowcaseExterior(
                sim.LastElevatorDeflection,
                sim.LastAileronDeflection,
                sim.LastRudderDeflection,
                sim.FlapPosition,
                sim.GearPosition,
                sim.CoolantC,
                sim.Telemetry.OnGround,
                sim.Telemetry.SpeedMs,
                fwdSpeed,
                rpm0,
                sim.EngineFeatheredAt(0),
                controls.Radiator,
                System.Math.Max(controls.Brake, 0.5 * (controls.BrakeLeft + controls.BrakeRight)),
                sim.LastGearCompressionAt(0),
                sim.LastGearNormalLoadAt(0),
                sim.LastGearCompressionAt(1),
                sim.LastGearNormalLoadAt(1),
                sim.LastGearNormalLoadAt(2),
                delta);
        }
        else if (_useFleetLivingExterior)
        {
            double fwdSpeed = sim.State.Orientation.InverseRotate(sim.State.VelocityEnu).X;
            UpdateFleetLivingExterior(
                sim.LastElevatorDeflection,
                sim.LastAileronDeflection,
                sim.LastRudderDeflection,
                sim.GearPosition,
                sim.CoolantC,
                sim.Telemetry.OnGround,
                sim.Telemetry.SpeedMs,
                fwdSpeed,
                rpm0,
                controls.Radiator,
                System.Math.Max(controls.Brake, 0.5 * (controls.BrakeLeft + controls.BrakeRight)),
                sim.LastGearNormalLoadAt(0),
                sim.LastGearNormalLoadAt(1),
                sim.LastGearNormalLoadAt(2),
                delta);
        }
        if (_heroCockpit is SpitfireCockpit spitfireCockpit)
        {
            spitfireCockpit.SetCanopySlideOffset(_lastCanopyOffsetM);
            if (spitfireCockpit.Root.Visible)
            {
                spitfireCockpit.UpdateFrom(sim, delta, controls, trueHeadingDegrees);
            }
        }
        else if (_heroCockpit is { Root.Visible: true } heroCockpit)
        {
            heroCockpit.UpdateFrom(sim, trueHeadingDegrees);
        }
        else if (_fighterCockpit is { Root.Visible: true } fighterCockpit)
        {
            fighterCockpit.UpdateFrom(sim, delta, controls, trueHeadingDegrees);
        }
        else if (_cockpitView)
        {
            UpdateNeedles(sim);
        }
        _damageDecals?.Update(sim.Damage, damageTarget);
    }

    /// <summary>
    /// Drives the 3D gauge needles from sim telemetry. The 2D CockpitPanel stays
    /// authoritative; these needles only add depth to the 3D interior.
    /// </summary>
    private void UpdateNeedles(AircraftSimulator sim)
    {
        if (_needles.Count == 0)
        {
            return;
        }
        SetNeedle("NeedleAirspeed", sim.Telemetry.SpeedMs * 2.23693629, 0.0, 400.0, -135.0f, 270.0f);
        SetNeedle("NeedleAltimeter", sim.State.AltitudeMeters * 3.2808399 % 1000.0,
            0.0, 1000.0, -150.0f, 300.0f);
        SetNeedle("NeedleRpm", sim.EngineRpm, 0.0, 3500.0, -135.0f, 270.0f);
        SetNeedle("NeedleManifold", sim.ManifoldPressureInHg, 0.0, 70.0, -135.0f, 270.0f);
        SetNeedle("NeedleCoolant", sim.CoolantC, 0.0, 150.0, -135.0f, 270.0f);
        SetNeedle("NeedleFuel", sim.State.FuelKg, 0.0, 900.0, -135.0f, 270.0f);
        SetNeedle("NeedleOil", sim.OilC, 0.0, 120.0, -135.0f, 270.0f);
    }

    private void SetNeedle(
        string name, double value, double min, double max,
        float startDegrees, float sweepDegrees)
    {
        if (!_needles.TryGetValue(name, out Node3D? needle))
        {
            return;
        }
        float fraction = (float)Math.Clamp((value - min) / (max - min), 0.0, 1.0);
        needle.Rotation = new Vector3(
            0.0f, 0.0f, Mathf.DegToRad(startDegrees + fraction * sweepDegrees));
    }

    private void CachePartNodes(Node root)
    {
        if (root is Node3D node3D)
        {
            string name = node3D.Name.ToString();
            if (name.StartsWith("Part_", StringComparison.Ordinal))
            {
                if (Enum.TryParse(name.AsSpan(5), out AirframePartId partId))
                {
                    _partNodes[(int)partId] = node3D;
                }
            }
            else if (name.StartsWith("Stub_", StringComparison.Ordinal))
            {
                if (Enum.TryParse(name.AsSpan(5), out AirframePartId partId))
                {
                    _stubNodes[(int)partId] = node3D;
                }
            }
        }

        int childCount = root.GetChildCount();
        for (int i = 0; i < childCount; i++)
        {
            CachePartNodes(root.GetChild(i));
        }
    }

    public void UpdateRemoteAirframeDamage(
        AirframeDamageState? damage,
        Vec3 positionEnu,
        Quat orientation,
        Vec3 velocityEnu,
        double delta)
    {
        if (damage is not null && (!damage.IsIntact || _syncedDetachedMask != 0u || _debrisModel.ActiveCount > 0))
        {
            SyncAirframeDamage(damage, positionEnu, orientation, velocityEnu, delta);
        }
    }

    private void SyncAirframeDamage(
        AirframeDamageState damage,
        Vec3 positionEnu,
        Quat orientation,
        Vec3 velocityEnu,
        double delta)
    {
        if (!_partNodesCached)
        {
            _partNodesCached = true;
            CachePartNodes(this);
        }

        uint newMask = damage.DetachedMask;
        if (newMask != _syncedDetachedMask)
        {
            for (int i = 0; i < AirframePartHierarchy.PartCount; i++)
            {
                bool detached = (newMask & (1u << i)) != 0u;
                if (_partNodes[i] is { } pn)
                {
                    pn.Visible = !detached;
                }
                if (_stubNodes[i] is { } sn)
                {
                    sn.Visible = detached;
                }
            }

            _debrisModel.SpawnForDetachedMask(
                _syncedDetachedMask,
                newMask,
                positionEnu,
                orientation,
                velocityEnu);
            _syncedDetachedMask = newMask;
        }

        _debrisModel.Step(delta);
        if (_debrisModel.ActiveCount <= 0)
        {
            if (_debrisNode is not null && _debrisNode.Visible)
            {
                _debrisMultiMesh!.VisibleInstanceCount = 0;
                _debrisNode.Visible = false;
            }
            return;
        }

        if (_debrisMultiMesh is null)
        {
            _debrisMultiMesh = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                InstanceCount = AirframeDebrisModel.MaxPieces,
                VisibleInstanceCount = 0,
                Mesh = new BoxMesh { Size = Vector3.One },
            };
            _debrisNode = new MultiMeshInstance3D
            {
                Name = "AirframeDebrisPool",
                TopLevel = true,
                Multimesh = _debrisMultiMesh,
                MaterialOverride = _airframeMaterial ?? new StandardMaterial3D
                {
                    AlbedoColor = new Color(0.28f, 0.30f, 0.27f),
                    Roughness = 0.65f,
                    Metallic = 0.25f,
                },
            };
            AddChild(_debrisNode);
        }

        Transform3D parentXform = GlobalTransform;
        Vec3 simPos = positionEnu;
        int vis = 0;
        ReadOnlySpan<AirframeDebrisModel.Piece> pieces = _debrisModel.Pieces;
        for (int i = 0; i < pieces.Length; i++)
        {
            ref readonly AirframeDebrisModel.Piece piece = ref pieces[i];
            if (!piece.Active)
            {
                continue;
            }

            Vec3 relEnu = piece.Position - simPos;
            Vector3 relGodot = new((float)relEnu.X, (float)relEnu.Z, -(float)relEnu.Y);
            Basis rot = SimBridge.ToGodot(piece.Orientation);
            Vector3 scale = new(
                (float)piece.HalfExtents.Y * 2.0f,
                (float)piece.HalfExtents.Z * 2.0f,
                (float)piece.HalfExtents.X * 2.0f);
            _debrisMultiMesh.SetInstanceTransform(vis++, new Transform3D(rot.Scaled(scale), parentXform.Origin + relGodot));
        }

        _debrisMultiMesh.VisibleInstanceCount = vis;
        _debrisNode!.Visible = vis > 0;
    }

    public void UpdateExternal(double rpm, double flapPosition, double gearPosition, double delta)
    {
        UpdateEngines(rpm, rpm, rpm, rpm, flapPosition, gearPosition, delta);
        if (_useShowcaseExterior)
        {
            // External callers (Gallery apron, multiplayer remote players): apply true
            // 85 deg split flaps, outward-up hydraulic main gear, and fixed Mk IX tailwheel;
            // keep canopy closed unless explicitly overridden so Gallery views stay consistent.
            UpdateShowcaseExterior(
                elevator: 0.0,
                aileron: 0.0,
                rudder: 0.0,
                flapPosition: flapPosition,
                gearPosition: gearPosition,
                coolantC: 70.0,
                onGround: false,
                speedMs: 100.0,
                forwardSpeedMs: 0.0,
                engineRpm: rpm,
                feathered: false,
                manualRadiator: 0.5,
                brake: 0.0,
                gearLeftCompM: SpitfireExteriorMotionModel.OleoStaticReferenceM,
                gearLeftLoadN: SpitfireExteriorMotionModel.OleoStaticReferenceLoadN,
                gearRightCompM: SpitfireExteriorMotionModel.OleoStaticReferenceM,
                gearRightLoadN: SpitfireExteriorMotionModel.OleoStaticReferenceLoadN,
                gearTailLoadN: 0.0,
                delta: delta);
        }
        else if (_useFleetLivingExterior)
        {
            UpdateFleetLivingExterior(
                elevator: 0.0,
                aileron: 0.0,
                rudder: 0.0,
                gearPosition: gearPosition,
                coolantC: 70.0,
                onGround: false,
                speedMs: 100.0,
                forwardSpeedMs: 0.0,
                engineRpm: rpm,
                manualRadiator: 0.5,
                brake: 0.0,
                gearLeftLoadN: 0.0,
                gearRightLoadN: 0.0,
                gearThirdLoadN: 0.0,
                delta: delta);
        }
    }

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

    /// <summary>
    /// Showcase update driven by the interactive Aircraft Gallery (living demo, flaps/gear
    /// toggles, and cockpit night/day lighting sync). Leaves <see cref="UpdateExternal"/>
    /// bit-identical for batch snapshot capture and multiplayer callers.
    /// </summary>
    public void UpdateShowcaseExternal(
        double rpm,
        double flapPosition,
        double gearPosition,
        double elevator,
        double aileron,
        double rudder,
        double radiator,
        double throttle,
        double delta)
    {
        _wheelGroundFx?.HideAndClear(disableForGallery: true);
        UpdateEngines(rpm, rpm, rpm, rpm, flapPosition, gearPosition, delta);
        double clampedRad = System.Math.Clamp(radiator, 0.0, 1.0);
        double manualRad = 0.5 + 0.5 * clampedRad;
        double coolantC = 70.0 + 38.0 * clampedRad;

        if (_useShowcaseExterior)
        {
            UpdateShowcaseExterior(
                elevator: elevator,
                aileron: aileron,
                rudder: rudder,
                flapPosition: flapPosition,
                gearPosition: gearPosition,
                coolantC: coolantC,
                onGround: false,
                speedMs: 100.0,
                forwardSpeedMs: 0.0,
                engineRpm: rpm,
                feathered: false,
                manualRadiator: manualRad,
                brake: 0.0,
                gearLeftCompM: SpitfireExteriorMotionModel.OleoStaticReferenceM,
                gearLeftLoadN: SpitfireExteriorMotionModel.OleoStaticReferenceLoadN,
                gearRightCompM: SpitfireExteriorMotionModel.OleoStaticReferenceM,
                gearRightLoadN: SpitfireExteriorMotionModel.OleoStaticReferenceLoadN,
                gearTailLoadN: 0.0,
                delta: delta);
        }
        else if (_useFleetLivingExterior)
        {
            UpdateFleetLivingExterior(
                elevator: elevator,
                aileron: aileron,
                rudder: rudder,
                gearPosition: gearPosition,
                coolantC: coolantC,
                onGround: false,
                speedMs: 100.0,
                forwardSpeedMs: 0.0,
                engineRpm: rpm,
                manualRadiator: manualRad,
                brake: 0.0,
                gearLeftLoadN: 0.0,
                gearRightLoadN: 0.0,
                gearThirdLoadN: 0.0,
                delta: delta);
        }

        if (_cockpitView)
        {
            SyncCockpitAtmosphere();
            if (_heroCockpit is SpitfireCockpit spitfireCockpit)
            {
                spitfireCockpit.UpdateShowcaseIndicators(
                    elevator, aileron, rudder, throttle, rpm, flapPosition, gearPosition);
            }
            else if (_fighterCockpit is not null)
            {
                _fighterCockpit.UpdateShowcaseIndicators(gearPosition, flapPosition);
            }
        }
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

    /// <summary>Updates per-wheel ground contact shadows against the terrain/airfield surface.</summary>
    public void UpdateGroundContact(
        IGroundSurface ground, World.RenderOrigin origin, IronSkies.FlightModel.Math.Vec3 positionEnu, double gearPosition)
    {
        double aglMeters = positionEnu.Z - ground.HeightAt(positionEnu.X, positionEnu.Y);
        _wheelGroundFx?.UpdateGroundContext(ground, origin, positionEnu, aglMeters);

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

    private void UpdateEngines(
        double rpm0, double rpm1, double rpm2, double rpm3,
        double flapPosition, double gearPosition, double delta)
    {
        SyncExteriorCanopyAtmosphere();

        if (_fallbackPlane is not null)
        {
            _fallbackPlane.UpdateExternal(rpm0, flapPosition, gearPosition, delta);
            return;
        }

        if (_fallbackBomber is not null)
        {
            _fallbackBomber.UpdateExternal(rpm0, flapPosition, gearPosition, delta);
            return;
        }

        // Engine order is the aircraft.json engines array; the model contract nodes
        // are Propeller (single), PropellerL then PropellerR (twins), etc.
        float tipVapour = _spitfireCombatFx?.LastPropTipVapour ?? 0.0f;
        float cockpitViewParam = _cockpitView ? 1.0f : 0.0f;
        for (int i = 0; i < _propellers.Count; i++)
        {
            double rpm = i switch
            {
                0 => rpm0,
                1 => rpm1,
                2 => rpm2,
                _ => rpm3,
            };
            float spinSign = (_propBlurProfile.CounterRotatingPortEngine && i == 0) ? -1.0f : 1.0f;
            float rpmFraction = (float)(rpm / 3000.0);
            _propellers[i].RotateZ(spinSign * rpmFraction * 90.0f * (float)delta);
            if (i < _propDiscs.Count)
            {
                if (_useShowcasePropBlur && i < _propBlurMaterials.Count)
                {
                    FleetExhaustAndPropModel.PropBlurUpdate propUpdate = FleetExhaustAndPropModel.StepPropBlur(
                        _aircraftId, in _propBlurProfile, i, rpm, delta, _propBlurPhases[i]);
                    _propDiscs[i].Visible = propUpdate.DiscVisible;
                    if (i < _propBladeGroups.Count && _propBladeGroups[i].Length > 0)
                    {
                        // Hide only the rotating blade meshes so spinners, hub domes, and cooling fans stay visible.
                        Node3D[] blades = _propBladeGroups[i];
                        for (int b = 0; b < blades.Length; b++)
                        {
                            blades[b].Visible = propUpdate.BladesVisible;
                        }
                        _propellers[i].Visible = true;
                    }
                    else
                    {
                        _propellers[i].Visible = propUpdate.BladesVisible;
                    }

                    if (propUpdate.DiscVisible)
                    {
                        _propBlurPhases[i] = propUpdate.SpinPhaseRad;
                        ShaderMaterial mat = _propBlurMaterials[i];
                        mat.SetShaderParameter(PropBlurRpmNorm, propUpdate.RpmNorm);
                        mat.SetShaderParameter(PropBlurSpinPhase, propUpdate.SpinPhaseRad);
                        mat.SetShaderParameter(PropBlurCockpitView, cockpitViewParam);
                        mat.SetShaderParameter(PropBlurTipVapour, tipVapour);
                    }
                }
                else
                {
                    _propDiscs[i].Visible = rpm > 350.0;
                    _propellers[i].Visible = !HasActiveHeroCockpit || !_propDiscs[i].Visible;
                }
            }
        }

        UpdateShowcaseExhaust(rpm0, rpm1, rpm2, rpm3, gearPosition, delta);
        UpdateNavAndLandingLights(gearPosition, delta);

        if (_useShowcaseExterior)
        {
            return;
        }

        float flap = (float)flapPosition * 0.7f;
        if (_flapLeft is not null)
        {
            _flapLeft.Rotation = new Vector3(flap, 0.0f, 0.0f);
        }
        if (_flapRight is not null)
        {
            _flapRight.Rotation = new Vector3(flap, 0.0f, 0.0f);
        }

        bool gearDown = gearPosition > 0.04;
        float gearScale = (float)Math.Max(0.05, gearPosition);
        if (_aircraftId == "b24j")
        {
            foreach (var (left, right, nose, ball, ballRestY) in _liberatorMechanisms)
            {
                SetLiberatorMainGear(left, gearPosition, -1.0f);
                SetLiberatorMainGear(right, gearPosition, 1.0f);
                SetGearLeg(nose, gearDown, gearScale);
                if (ball is not null)
                {
                    // Stow for landing; there is no separate player-operated turret lift.
                    ball.Position = new Vector3(ball.Position.X,
                        ballRestY + Mathf.Lerp(-0.33f, 0.55f, (float)gearPosition), ball.Position.Z);
                }
            }
        }
        else if (_me262Gear.Count > 0)
        {
            foreach (var (left, right, nose) in _me262Gear)
            {
                SetMe262MainGear(left, gearDown, gearPosition, 1.0f);
                SetMe262MainGear(right, gearDown, gearPosition, -1.0f);
                SetGearLeg(nose, gearDown, gearScale);
            }
        }
        else if (_aftFoldingGear.Count > 0)
        {
            foreach (var (left, right, tail) in _aftFoldingGear)
            {
                SetAftFoldingMainGear(left, gearDown, gearPosition);
                SetAftFoldingMainGear(right, gearDown, gearPosition);
                SetGearLeg(tail, gearDown, gearScale);
            }
        }
        else
        {
            SetGearLeg(_gearMainLeft, gearDown, gearScale);
            SetGearLeg(_gearMainRight, gearDown, gearScale);
            SetGearLeg(_gearTail, gearDown, gearScale);
        }
    }

    private readonly record struct LiberatorMechanisms(
        Node3D? Left, Node3D? Right, Node3D? Nose, Node3D? Ball, float BallRestY);
    private readonly record struct AftFoldingGear(Node3D? Left, Node3D? Right, Node3D? Tail);
    private readonly record struct SpitfireExteriorRig(
        Node3D? AileronL,
        Node3D? AileronR,
        Node3D? ElevatorL,
        Node3D? ElevatorR,
        Node3D? Rudder,
        Node3D? FlapL,
        Node3D? FlapR,
        Node3D? GearMainL,
        Node3D? GearMainR,
        Node3D? GearTail,
        Node3D? GearOleoL,
        Vector3 GearOleoLRest,
        Node3D? GearOleoR,
        Vector3 GearOleoRRest,
        Node3D? GearWheelL,
        Node3D? GearWheelR,
        Node3D? GearWheelTail,
        Node3D? PropBlade0,
        Node3D? PropBlade1,
        Node3D? PropBlade2,
        Node3D? PropBlade3,
        Node3D? CanopyHood,
        Vector3 CanopyHoodRest,
        Node3D? RadiatorFlapL,
        Node3D? RadiatorFlapR);

    private void BindSpitfireExterior(Node3D model)
    {
        var canopyHood = model.FindChild("CanopyHood", true, false) as Node3D;
        var gearOleoL = model.FindChild("GearOleoL", true, false) as Node3D;
        var gearOleoR = model.FindChild("GearOleoR", true, false) as Node3D;
        _spitfireExteriorRigs.Add(new SpitfireExteriorRig(
            AileronL: model.FindChild("AileronL", true, false) as Node3D,
            AileronR: model.FindChild("AileronR", true, false) as Node3D,
            ElevatorL: model.FindChild("ElevatorL", true, false) as Node3D,
            ElevatorR: model.FindChild("ElevatorR", true, false) as Node3D,
            Rudder: model.FindChild("Rudder", true, false) as Node3D,
            FlapL: model.FindChild("FlapL", true, false) as Node3D,
            FlapR: model.FindChild("FlapR", true, false) as Node3D,
            GearMainL: model.FindChild("GearMainL", true, false) as Node3D,
            GearMainR: model.FindChild("GearMainR", true, false) as Node3D,
            GearTail: model.FindChild("GearTail", true, false) as Node3D,
            GearOleoL: gearOleoL,
            GearOleoLRest: gearOleoL?.Position ?? Vector3.Zero,
            GearOleoR: gearOleoR,
            GearOleoRRest: gearOleoR?.Position ?? Vector3.Zero,
            GearWheelL: model.FindChild("GearWheelL", true, false) as Node3D,
            GearWheelR: model.FindChild("GearWheelR", true, false) as Node3D,
            GearWheelTail: model.FindChild("GearWheelTail", true, false) as Node3D,
            PropBlade0: model.FindChild("PropBlade0", true, false) as Node3D,
            PropBlade1: model.FindChild("PropBlade1", true, false) as Node3D,
            PropBlade2: model.FindChild("PropBlade2", true, false) as Node3D,
            PropBlade3: model.FindChild("PropBlade3", true, false) as Node3D,
            CanopyHood: canopyHood,
            CanopyHoodRest: canopyHood?.Position ?? Vector3.Zero,
            RadiatorFlapL: model.FindChild("RadiatorFlapL", true, false) as Node3D,
            RadiatorFlapR: model.FindChild("RadiatorFlapR", true, false) as Node3D));
    }

    private void UpdateShowcaseExterior(
        double elevator,
        double aileron,
        double rudder,
        double flapPosition,
        double gearPosition,
        double coolantC,
        bool onGround,
        double speedMs,
        double forwardSpeedMs,
        double engineRpm,
        bool feathered,
        double manualRadiator,
        double brake,
        double gearLeftCompM,
        double gearLeftLoadN,
        double gearRightCompM,
        double gearRightLoadN,
        double gearTailLoadN,
        double delta)
    {
        SpitfireExteriorMotionModel.ControlSurfaceAngles cs =
            SpitfireExteriorMotionModel.ComputeControlSurfacesDeg(elevator, aileron, rudder);
        float flapDeg = SpitfireExteriorMotionModel.ComputeSplitFlapDeg(flapPosition);
        SpitfireExteriorMotionModel.MainGearAngles gear =
            SpitfireExteriorMotionModel.ComputeMainGearRetractionDeg(gearPosition);
        float canopyOffsetM = SpitfireExteriorMotionModel.StepCanopySlideOffsetM(
            ref _canopyState, delta, onGround, speedMs, engineRpm,
            _canopyOverrideMode, _canopyOverrideFraction);
        _lastCanopyOffsetM = canopyOffsetM;
        float radDeg = SpitfireExteriorMotionModel.ComputeRadiatorFlapDeg(
            coolantC, onGround, speedMs, manualRadiator);

        // Ground detail (r8): Vickers oleo compression, Dunlop tyre spin, and visual Rotol blade pitch.
        float oleoLeftM = SpitfireExteriorMotionModel.ComputeOleoOffsetM(gearLeftCompM, gearLeftLoadN, gearPosition);
        float oleoRightM = SpitfireExteriorMotionModel.ComputeOleoOffsetM(gearRightCompM, gearRightLoadN, gearPosition);
        float spinLeftRad = SpitfireExteriorMotionModel.StepWheelSpinRad(
            ref _wheelLeftSpin, delta, forwardSpeedMs, gearLeftLoadN > 100.0, brake, gearPosition,
            SpitfireExteriorMotionModel.MainTyreRadiusM);
        float spinRightRad = SpitfireExteriorMotionModel.StepWheelSpinRad(
            ref _wheelRightSpin, delta, forwardSpeedMs, gearRightLoadN > 100.0, brake, gearPosition,
            SpitfireExteriorMotionModel.MainTyreRadiusM);
        float spinTailRad = SpitfireExteriorMotionModel.StepWheelSpinRad(
            ref _wheelTailSpin, delta, forwardSpeedMs, gearTailLoadN > 50.0, 0.0, 1.0,
            SpitfireExteriorMotionModel.TailTyreRadiusM);
        float propPitchRad = Mathf.DegToRad(
            SpitfireExteriorMotionModel.ComputePropBladePitchDeltaDeg(speedMs, engineRpm, feathered));

        Basis aileronLBasis = new(SpitfireAileronLeftAxis, Mathf.DegToRad(cs.AileronLeftDeg));
        Basis aileronRBasis = new(SpitfireAileronRightAxis, Mathf.DegToRad(cs.AileronRightDeg));
        Basis elevatorLBasis = new(SpitfireElevatorLeftAxis, Mathf.DegToRad(cs.ElevatorLeftDeg));
        Basis elevatorRBasis = new(SpitfireElevatorRightAxis, Mathf.DegToRad(cs.ElevatorRightDeg));
        Basis rudderBasis = new(SpitfireRudderAxis, Mathf.DegToRad(cs.RudderDeg));
        Basis flapLBasis = new(SpitfireFlapLeftAxis, Mathf.DegToRad(flapDeg));
        Basis flapRBasis = new(SpitfireFlapRightAxis, Mathf.DegToRad(flapDeg));
        Basis gearLBasis = new(SpitfireGearLeftAxis, Mathf.DegToRad(gear.LeftDeg));
        Basis gearRBasis = new(SpitfireGearRightAxis, Mathf.DegToRad(gear.RightDeg));
        Basis radBasis = new(SpitfireRadiatorFlapAxis, Mathf.DegToRad(radDeg));
        Vector3 oleoLOffset = SpitfireOleoLeftUpAxis * oleoLeftM;
        Vector3 oleoROffset = SpitfireOleoRightUpAxis * oleoRightM;
        Basis wheelLBasis = new(Vector3.Right, spinLeftRad);
        Basis wheelRBasis = new(Vector3.Right, spinRightRad);
        Basis wheelTailBasis = new(Vector3.Right, spinTailRad);
        Basis blade0Basis = new(SpitfirePropBladeAxes[0], propPitchRad);
        Basis blade1Basis = new(SpitfirePropBladeAxes[1], propPitchRad);
        Basis blade2Basis = new(SpitfirePropBladeAxes[2], propPitchRad);
        Basis blade3Basis = new(SpitfirePropBladeAxes[3], propPitchRad);

        for (int i = 0; i < _spitfireExteriorRigs.Count; i++)
        {
            SpitfireExteriorRig rig = _spitfireExteriorRigs[i];
            if (rig.AileronL is not null) rig.AileronL.Basis = aileronLBasis;
            if (rig.AileronR is not null) rig.AileronR.Basis = aileronRBasis;
            if (rig.ElevatorL is not null) rig.ElevatorL.Basis = elevatorLBasis;
            if (rig.ElevatorR is not null) rig.ElevatorR.Basis = elevatorRBasis;
            if (rig.Rudder is not null) rig.Rudder.Basis = rudderBasis;
            if (rig.FlapL is not null) rig.FlapL.Basis = flapLBasis;
            if (rig.FlapR is not null) rig.FlapR.Basis = flapRBasis;
            if (rig.GearMainL is not null)
            {
                rig.GearMainL.Visible = true;
                rig.GearMainL.Basis = gearLBasis;
            }
            if (rig.GearMainR is not null)
            {
                rig.GearMainR.Visible = true;
                rig.GearMainR.Basis = gearRBasis;
            }
            if (rig.GearOleoL is not null) rig.GearOleoL.Position = rig.GearOleoLRest + oleoLOffset;
            if (rig.GearOleoR is not null) rig.GearOleoR.Position = rig.GearOleoRRest + oleoROffset;
            if (rig.GearWheelL is not null) rig.GearWheelL.Basis = wheelLBasis;
            if (rig.GearWheelR is not null) rig.GearWheelR.Basis = wheelRBasis;
            if (rig.GearWheelTail is not null) rig.GearWheelTail.Basis = wheelTailBasis;
            if (rig.PropBlade0 is not null) rig.PropBlade0.Basis = blade0Basis;
            if (rig.PropBlade1 is not null) rig.PropBlade1.Basis = blade1Basis;
            if (rig.PropBlade2 is not null) rig.PropBlade2.Basis = blade2Basis;
            if (rig.PropBlade3 is not null) rig.PropBlade3.Basis = blade3Basis;
            if (rig.GearTail is not null)
            {
                rig.GearTail.Visible = gear.TailWheelVisible;
                rig.GearTail.Scale = Vector3.One;
            }
            if (rig.CanopyHood is not null)
            {
                rig.CanopyHood.Position = rig.CanopyHoodRest + new Vector3(0.0f, 0.0f, canopyOffsetM);
            }
            if (rig.RadiatorFlapL is not null) rig.RadiatorFlapL.Basis = radBasis;
            if (rig.RadiatorFlapR is not null) rig.RadiatorFlapR.Basis = radBasis;
        }
    }

    private readonly record struct BoundSurface(Node3D? Node, Basis RestBasis, Vector3 RestPosition)
    {
        public static BoundSurface Bind(Node3D? node) =>
            node is not null ? new BoundSurface(node, node.Basis, node.Position) : default;
    }

    private readonly record struct FleetControlRig(
        BoundSurface AileronL,
        BoundSurface AileronR,
        BoundSurface ElevatorL,
        BoundSurface ElevatorR,
        BoundSurface RudderLeftOrSingle,
        BoundSurface RudderRight,
        BoundSurface RadiatorFlapLOrCenter,
        BoundSurface RadiatorFlapR,
        BoundSurface WheelLeft,
        BoundSurface WheelRight,
        BoundSurface WheelThird,
        Node3D? CanopyHood,
        Vector3 CanopyHoodRest);

    private static Vector3 ToGodotVec(FleetExteriorKinematicsModel.Vec3F v) =>
        new(v.X, v.Y, v.Z);

    private static void ApplyPivotRotation(
        in BoundSurface bound,
        in Basis localRot,
        in Vector3 localPivot)
    {
        Node3D? node = bound.Node;
        if (node is null)
        {
            return;
        }

        node.Basis = bound.RestBasis * localRot;
        if (localPivot != Vector3.Zero)
        {
            node.Position = bound.RestPosition + bound.RestBasis * (localPivot - localRot * localPivot);
        }
    }

    private void BindFleetControlRig(Node3D model)
    {
        // Twin-tail aircraft carry RudderL and RudderR under an empty Rudder parent node:
        // bind ONLY RudderL/RudderR (NEVER parent + children) to prevent double rotation.
        Node3D? rudderLeftOrSingle;
        Node3D? rudderRight = null;
        if (_fleetKinematics.HasTwinRudder)
        {
            rudderLeftOrSingle = model.FindChild("RudderL", true, false) as Node3D;
            rudderRight = model.FindChild("RudderR", true, false) as Node3D;
        }
        else
        {
            rudderLeftOrSingle = model.FindChild("Rudder", true, false) as Node3D;
        }

        Node3D? radLeftOrCenter = null;
        Node3D? radRight = null;
        if (_fleetKinematics.Radiator.HasRadiator)
        {
            if (_fleetKinematics.Radiator.IsSingleCenter)
            {
                radLeftOrCenter = model.FindChild("RadiatorFlap", true, false) as Node3D;
            }
            else
            {
                radLeftOrCenter = model.FindChild("RadiatorFlapL", true, false) as Node3D;
                radRight = model.FindChild("RadiatorFlapR", true, false) as Node3D;
            }
        }

        Node3D? wheelL = _fleetKinematics.MainWheelLeft.Enabled
            ? (model.FindChild("GearWheelL", true, false) as Node3D
               ?? model.FindChild("GearTyreMainL", true, false) as Node3D)
            : null;
        Node3D? wheelR = _fleetKinematics.MainWheelRight.Enabled
            ? (model.FindChild("GearWheelR", true, false) as Node3D
               ?? model.FindChild("GearTyreMainR", true, false) as Node3D)
            : null;
        Node3D? wheelThird = _fleetKinematics.ThirdWheel.Enabled
            ? (model.FindChild("GearWheelTail", true, false) as Node3D
               ?? model.FindChild("GearTailWheel", true, false) as Node3D
               ?? model.FindChild("GearNoseWheel", true, false) as Node3D
               ?? model.FindChild("GearTyreTail", true, false) as Node3D)
            : null;

        Node3D? canopyHood = _fleetKinematics.SlidingCanopyTravelM > 0.0f
            ? model.FindChild("CanopyHood", true, false) as Node3D
            : null;

        _fleetControlRigs.Add(new FleetControlRig(
            AileronL: BoundSurface.Bind(model.FindChild("AileronL", true, false) as Node3D),
            AileronR: BoundSurface.Bind(model.FindChild("AileronR", true, false) as Node3D),
            ElevatorL: BoundSurface.Bind(model.FindChild("ElevatorL", true, false) as Node3D),
            ElevatorR: BoundSurface.Bind(model.FindChild("ElevatorR", true, false) as Node3D),
            RudderLeftOrSingle: BoundSurface.Bind(rudderLeftOrSingle),
            RudderRight: BoundSurface.Bind(rudderRight),
            RadiatorFlapLOrCenter: BoundSurface.Bind(radLeftOrCenter),
            RadiatorFlapR: BoundSurface.Bind(radRight),
            WheelLeft: BoundSurface.Bind(wheelL),
            WheelRight: BoundSurface.Bind(wheelR),
            WheelThird: BoundSurface.Bind(wheelThird),
            CanopyHood: canopyHood,
            CanopyHoodRest: canopyHood?.Position ?? Vector3.Zero));
    }

    private void UpdateFleetLivingExterior(
        double elevator,
        double aileron,
        double rudder,
        double gearPosition,
        double coolantC,
        bool onGround,
        double speedMs,
        double forwardSpeedMs,
        double engineRpm,
        double manualRadiator,
        double brake,
        double gearLeftLoadN,
        double gearRightLoadN,
        double gearThirdLoadN,
        double delta)
    {
        if (_fleetControlRigs.Count == 0)
        {
            return;
        }

        FleetExteriorKinematicsModel.ControlSurfaceAngles cs =
            FleetExteriorKinematicsModel.ComputeControlSurfacesDeg(
                in _fleetKinematics, elevator, aileron, rudder);

        float radDeg = FleetExteriorKinematicsModel.ComputeRadiatorFlapDeg(
            in _fleetKinematics, coolantC, onGround, speedMs, manualRadiator);

        float canopyOffsetM = FleetExteriorKinematicsModel.StepCanopySlideOffsetM(
            in _fleetKinematics, ref _canopyState, delta, onGround, speedMs, engineRpm,
            _canopyOverrideMode, _canopyOverrideFraction);
        _lastCanopyOffsetM = canopyOffsetM;

        float spinLeftRad = FleetExteriorKinematicsModel.StepWheelSpinRad(
            _fleetKinematics.MainWheelLeft, ref _wheelLeftSpin, delta, forwardSpeedMs,
            gearLeftLoadN > 100.0, brake, gearPosition);
        float spinRightRad = FleetExteriorKinematicsModel.StepWheelSpinRad(
            _fleetKinematics.MainWheelRight, ref _wheelRightSpin, delta, forwardSpeedMs,
            gearRightLoadN > 100.0, brake, gearPosition);
        float spinThirdRad = FleetExteriorKinematicsModel.StepWheelSpinRad(
            _fleetKinematics.ThirdWheel, ref _wheelTailSpin, delta, forwardSpeedMs,
            gearThirdLoadN > 50.0, 0.0, gearPosition);

        Basis aileronLRot = new(ToGodotVec(_fleetKinematics.AileronLeft.Axis), Mathf.DegToRad(cs.AileronLeftDeg));
        Basis aileronRRot = new(ToGodotVec(_fleetKinematics.AileronRight.Axis), Mathf.DegToRad(cs.AileronRightDeg));
        Basis elevatorLRot = new(ToGodotVec(_fleetKinematics.ElevatorLeft.Axis), Mathf.DegToRad(cs.ElevatorLeftDeg));
        Basis elevatorRRot = new(ToGodotVec(_fleetKinematics.ElevatorRight.Axis), Mathf.DegToRad(cs.ElevatorRightDeg));
        float rudderRad = Mathf.DegToRad(cs.RudderDeg);
        Basis rudderLRot = new(ToGodotVec(_fleetKinematics.RudderLeftOrSingle.Axis), rudderRad);
        Basis rudderRRot = _fleetKinematics.HasTwinRudder
            ? new(ToGodotVec(_fleetKinematics.RudderRight.Axis), rudderRad)
            : Basis.Identity;

        Basis radRot = _fleetKinematics.Radiator.HasRadiator
            ? new(ToGodotVec(_fleetKinematics.Radiator.Hinge.Axis), Mathf.DegToRad(radDeg))
            : Basis.Identity;

        Basis wheelLRot = _fleetKinematics.MainWheelLeft.Enabled
            ? new(ToGodotVec(_fleetKinematics.MainWheelLeft.AxleAxis), spinLeftRad)
            : Basis.Identity;
        Basis wheelRRot = _fleetKinematics.MainWheelRight.Enabled
            ? new(ToGodotVec(_fleetKinematics.MainWheelRight.AxleAxis), spinRightRad)
            : Basis.Identity;
        Basis wheelThirdRot = _fleetKinematics.ThirdWheel.Enabled
            ? new(ToGodotVec(_fleetKinematics.ThirdWheel.AxleAxis), spinThirdRad)
            : Basis.Identity;

        Vector3 aileronLPivot = ToGodotVec(_fleetKinematics.AileronLeft.Pivot);
        Vector3 aileronRPivot = ToGodotVec(_fleetKinematics.AileronRight.Pivot);
        Vector3 elevatorLPivot = ToGodotVec(_fleetKinematics.ElevatorLeft.Pivot);
        Vector3 elevatorRPivot = ToGodotVec(_fleetKinematics.ElevatorRight.Pivot);
        Vector3 rudderLPivot = ToGodotVec(_fleetKinematics.RudderLeftOrSingle.Pivot);
        Vector3 rudderRPivot = ToGodotVec(_fleetKinematics.RudderRight.Pivot);
        Vector3 radPivot = ToGodotVec(_fleetKinematics.Radiator.Hinge.Pivot);
        Vector3 wheelLPivot = ToGodotVec(_fleetKinematics.MainWheelLeft.LocalCenter);
        Vector3 wheelRPivot = ToGodotVec(_fleetKinematics.MainWheelRight.LocalCenter);
        Vector3 wheelThirdPivot = ToGodotVec(_fleetKinematics.ThirdWheel.LocalCenter);
        Vector3 canopyOffset = new(0.0f, 0.0f, canopyOffsetM);

        for (int i = 0; i < _fleetControlRigs.Count; i++)
        {
            FleetControlRig rig = _fleetControlRigs[i];
            ApplyPivotRotation(rig.AileronL, in aileronLRot, in aileronLPivot);
            ApplyPivotRotation(rig.AileronR, in aileronRRot, in aileronRPivot);
            ApplyPivotRotation(rig.ElevatorL, in elevatorLRot, in elevatorLPivot);
            ApplyPivotRotation(rig.ElevatorR, in elevatorRRot, in elevatorRPivot);
            ApplyPivotRotation(rig.RudderLeftOrSingle, in rudderLRot, in rudderLPivot);
            if (_fleetKinematics.HasTwinRudder)
            {
                ApplyPivotRotation(rig.RudderRight, in rudderRRot, in rudderRPivot);
            }
            if (_fleetKinematics.Radiator.HasRadiator)
            {
                ApplyPivotRotation(rig.RadiatorFlapLOrCenter, in radRot, in radPivot);
                if (!_fleetKinematics.Radiator.IsSingleCenter)
                {
                    ApplyPivotRotation(rig.RadiatorFlapR, in radRot, in radPivot);
                }
            }
            if (_fleetKinematics.MainWheelLeft.Enabled)
            {
                ApplyPivotRotation(rig.WheelLeft, in wheelLRot, in wheelLPivot);
            }
            if (_fleetKinematics.MainWheelRight.Enabled)
            {
                ApplyPivotRotation(rig.WheelRight, in wheelRRot, in wheelRPivot);
            }
            if (_fleetKinematics.ThirdWheel.Enabled)
            {
                ApplyPivotRotation(rig.WheelThird, in wheelThirdRot, in wheelThirdPivot);
            }
            if (rig.CanopyHood is not null)
            {
                rig.CanopyHood.Position = rig.CanopyHoodRest + canopyOffset;
            }
        }
    }

    private void BindAftFoldingGear(Node3D model) => _aftFoldingGear.Add(new AftFoldingGear(
        model.FindChild("GearMainL", true, false) as Node3D,
        model.FindChild("GearMainR", true, false) as Node3D,
        model.FindChild("GearTail", true, false) as Node3D));

    private static void SetAftFoldingMainGear(Node3D? leg, bool visible, double extension)
    {
        if (leg is not null)
        {
            // Fold aft about the nacelle trunnion; the fully stowed wheel is behind the skin.
            leg.Rotation = new Vector3(Mathf.Lerp(-1.68f, 0.0f, (float)extension), 0.0f, 0.0f);
            leg.Visible = visible;
        }
    }

    private void BindMe262Gear(Node3D model) => _me262Gear.Add((
        model.FindChild("GearMainL", true, false) as Node3D,
        model.FindChild("GearMainR", true, false) as Node3D,
        model.FindChild("GearTail", true, false) as Node3D));

    private static void SetMe262MainGear(Node3D? leg, bool visible, double extension, float side)
    {
        if (leg is not null)
        {
            leg.Rotation = new Vector3(0.0f, 0.0f, side * (1.0f - (float)extension) * Mathf.Pi * 0.5f);
            leg.Visible = visible;
        }
    }

    private void BindLiberatorMechanisms(Node3D model)
    {
        var ball = model.FindChild("BallTurretLift", true, false) as Node3D;
        _liberatorMechanisms.Add(new LiberatorMechanisms(
            model.FindChild("GearMainL", true, false) as Node3D,
            model.FindChild("GearMainR", true, false) as Node3D,
            model.FindChild("GearTail", true, false) as Node3D,
            ball, ball?.Position.Y ?? 0.0f));
    }

    private static void SetLiberatorMainGear(Node3D? leg, double extension, float side)
    {
        if (leg is null)
        {
            return;
        }

        float folding = 1.0f - (float)extension;
        // The leg shortens into the well as it swings outboard.
        leg.Rotation = new Vector3(0.0f, 0.0f, side * folding * Mathf.Pi * 0.5f);
        leg.Scale = new Vector3(1.0f, 1.0f - 0.24f * folding, 1.0f);
    }

    private static void SetGearLeg(Node3D? leg, bool down, float scale)
    {
        if (leg is null)
        {
            return;
        }

        leg.Visible = down;
        leg.Scale = new Vector3(1.0f, scale, 1.0f);
    }

    public void SetCockpitPanelOffset(Vector3 offset)
    {
        if (_heroCockpit is SpitfireCockpit spitfireCockpit)
        {
            spitfireCockpit.SetPanelOffset(offset);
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

    public void SetCockpitView(bool active, bool useHeroCockpit = true)
    {
        _isPlayerAircraft = true;
        if (_cockpitView == active)
        {
            return;
        }

        _cockpitView = active;
        if (_useShowcasePropBlur)
        {
            foreach (ShaderMaterial mat in _propBlurMaterials)
            {
                mat.SetShaderParameter(PropBlurCockpitView, active ? 1.0f : 0.0f);
            }
        }
        if (_fallbackPlane is not null)
        {
            _fallbackPlane.SetCockpitView(active);
            return;
        }
        if (_fallbackBomber is not null)
        {
            return;
        }

        if (_fuselageCentre is not null)
        {
            _fuselageCentre.Visible = !active;
        }
        if (_canopy is not null)
        {
            _canopy.Visible = !active || _aircraftId == "mosquito-fb6";
        }
        if (_useShowcaseExterior && _spitfireExteriorRigs.Count > 0 && _spitfireExteriorRigs[0].CanopyHood is { } lod0Hood)
        {
            lod0Hood.Visible = !active;
        }
        if (active && useHeroCockpit && !_heroCockpitTried)
        {
            _heroCockpitTried = true;
            if (_aircraftId == "spitfire-mk9")
            {
                _heroCockpit = SpitfireCockpit.Load(
                    this, "res://assets/aircraft/spitfire-mk9/model/spitfire-mk9_cockpit.glb");
            }
            else if (_aircraftId == "tempest-v")
            {
                _heroCockpit = TempestCockpit.Load(
                    this, "res://assets/aircraft/tempest-v/model/tempest-v_cockpit.glb");
            }
            else if (_aircraftId == "spitfire-mk14")
            {
                _heroCockpit = SpitfireMk14Cockpit.Load(
                    this, "res://assets/aircraft/spitfire-mk14/model/spitfire-mk14_cockpit.glb");
            }
            else if (_aircraftId is "bf109-g6" or "bf109-k4" or "fw190-a8" or "fw190-d9"
                     or "p51d-25" or "p47d-25" or "typhoon-1b" or "me262-a1a" or "p38j" or "mosquito-fb6" or "bf110-g4" or "ar234-b2" or "a20g" or "ju88-a4" or "b25j" or "b26b" or "he111-h16" or "c47" or "b17g" or "b24j" or "lancaster-b1" or "halifax-b3" or "ju52-3m")
            {
                _fighterCockpit = FighterCockpit.Load(this, _aircraftId);
            }
        }
        if (_heroCockpit is not null)
        {
            bool heroVisible = active && useHeroCockpit;
            _heroCockpit.Root.Visible = heroVisible;
            if (_heroCockpit is SpitfireCockpit spitfireCockpit)
            {
                spitfireCockpit.SetActive(heroVisible);
            }
            else if (!heroVisible)
            {
                _heroCockpit.Root.Position = Vector3.Zero;
            }
        }
        if (_fighterCockpit is not null)
        {
            bool fighterVisible = active && useHeroCockpit;
            _fighterCockpit.Root.Visible = fighterVisible;
            if (!fighterVisible)
            {
                _fighterCockpit.Root.Position = Vector3.Zero;
            }
        }
        if (_aircraftId == "p38j")
        {
            foreach (Node3D fitting in _lightningCanopyFittings)
            {
                fitting.Visible = !HasActiveHeroCockpit;
            }
        }
        if (_aircraftId == "ar234-b2")
        {
            foreach (Node3D fitting in _ar234NoseFittings)
            {
                fitting.Visible = !HasActiveHeroCockpit;
            }
        }
        if (_aircraftId == "he111-h16")
        {
            bool heroHe111 = HasActiveHeroCockpit;
            foreach (Node3D fitting in _he111HiddenFittings)
            {
                fitting.Visible = !heroHe111;
            }
            SetHe111Cutaways(heroHe111);
        }
        if (_aircraftId == "c47")
        {
            bool heroC47 = HasActiveHeroCockpit;
            foreach (Node3D fitting in _c47HiddenFittings)
            {
                fitting.Visible = !heroC47;
            }
            SetC47Cutaways(heroC47);
        }
        if (_aircraftId == "b17g")
        {
            bool heroB17g = HasActiveHeroCockpit;
            foreach (Node3D fitting in _b17gHiddenFittings)
            {
                fitting.Visible = !heroB17g;
            }
            SetB17gCutaways(heroB17g);
        }
        if (_aircraftId == "b24j")
        {
            bool heroB24j = HasActiveHeroCockpit;
            foreach (Node3D fitting in _b24jHiddenFittings)
            {
                fitting.Visible = !heroB24j;
            }
            SetB24jCutaways(heroB24j);
        }
        if (_aircraftId == "lancaster-b1")
        {
            bool heroLancaster = HasActiveHeroCockpit;
            foreach (Node3D fitting in _lancasterHiddenFittings)
            {
                fitting.Visible = !heroLancaster;
            }
            SetLancasterCutaways(heroLancaster);
        }
        if (_aircraftId == "halifax-b3")
        {
            bool heroHalifax = HasActiveHeroCockpit;
            foreach (Node3D fitting in _halifaxHiddenFittings)
            {
                fitting.Visible = !heroHalifax;
            }
            SetHalifaxCutaways(heroHalifax);
        }
        if (_aircraftId == "ju52-3m")
        {
            bool heroJu52 = HasActiveHeroCockpit;
            foreach (Node3D fitting in _ju52HiddenFittings)
            {
                fitting.Visible = !heroJu52;
            }
            SetJu52Cutaways(heroJu52);
        }
        if (_aircraftId is "p38j" or "mosquito-fb6" or "bf110-g4" or "ar234-b2" or "a20g" or "ju88-a4" or "b25j" or "b26b" or "he111-h16" or "c47")
        {
            bool hero = HasActiveHeroCockpit;
            if (_aircraftId == "mosquito-fb6" && _canopy is not null)
            {
                _canopy.Visible = !hero;
            }
            SetTwinCockpitSkin(hero);
        }
        if (_legacyCanopyFrame is not null)
        {
            _legacyCanopyFrame.Visible = !HasActiveHeroCockpit;
        }
        if (_cockpitInterior is not null)
        {
            _cockpitInterior.Visible = active && !HasActiveHeroCockpit;
        }
        if (_damageDecals is not null)
        {
            _damageDecals.Visible = !active;
        }
        _spitfireCombatFx?.SetCockpitView(active);
        if (_pilotLod0 is not null)
        {
            _pilotLod0.Visible = !active;
        }
        if (_pilotLod1 is not null)
        {
            _pilotLod1.Visible = !active;
        }
        foreach (Node3D lod in _lods)
        {
            lod.Visible = !active;
        }
        if (_imposter is not null)
        {
            _imposter.Visible = !active;
        }
    }

    private void SetTwinCockpitSkin(bool active)
    {
        if (_twinSkin is null || _twinSkin.Mesh is not Mesh source)
        {
            if (active)
            {
                GD.PushError($"[cockpit] {_aircraftId} exterior is missing the cutaway skin mesh.");
            }
            return;
        }
        if (active && _twinCockpitSkin is null)
        {
            _twinExteriorSkin = source;
            var cutaway = new ArrayMesh();
            // Only open the roof inside the hero liner. Chase, other players,
            // and legacy views use the original mesh.
            Aabb roof = _aircraftId == "p38j"
                ? new(new(-0.39f, 0.14f, -0.66f), new(0.78f, 0.61f, 1.21f))
                : new(new(-0.46f, -0.27f, -1.69f), new(0.92f, 1.13f, 1.38f));
            for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
            {
                var arrays = source.SurfaceGetArrays(surface);
                var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                var retained = new List<int>(indices.Length);
                string matName = source.SurfaceGetMaterial(surface)?.ResourceName.ToString() ?? string.Empty;
                for (int i = 0; i < indices.Length; i += 3)
                {
                    Vector3 a = vertices[indices[i]];
                    Vector3 b = vertices[indices[i + 1]];
                    Vector3 c = vertices[indices[i + 2]];
                    Vector3 mid = (a + b + c) / 3.0f;
                    // Do not drop long wing-root polygons that only cross the aperture.
                    float span = Mathf.Max(Mathf.Abs(a.X), Mathf.Max(Mathf.Abs(b.X), Mathf.Abs(c.X)));
                    if (_aircraftId == "bf110-g4")
                    {
                        bool dropBf110 = false;
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropBf110 = mid.Z >= -2.16f && mid.Z <= -0.42f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropBf110 = mid.Z >= -2.14f && mid.Z <= -0.43f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            // Cut only the top crown strictly inside the canopy sill (Y > 0.66, span < 0.305)
                            // and the internal wing carry-through box aft of the instrument panel (Z >= -1.62, Y < 0.58),
                            // leaving the entire exterior fuselage shoulder 100% smooth and unbroken.
                            bool roofCut = mid.Z >= -1.78f && mid.Z <= -0.45f && mid.Y > 0.66f && span < 0.305f;
                            bool wingCut = mid.Z >= -1.62f && mid.Z <= -0.45f
                                && mid.Y > -0.05f && mid.Y < 0.58f && Mathf.Abs(mid.X) < 0.33f && span < 0.49f;
                            dropBf110 = roofCut || wingCut;
                        }
                        if (dropBf110)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "a20g")
                    {
                        bool dropA20g = false;
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropA20g = mid.Z <= -0.78f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropA20g = mid.Z <= -0.78f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            // ExteriorStatic has a +0.2104 m world-Y shift (COG_Z_SHIFT), so mesh-local
                            // mid.Y = worldY - 0.2104. Cut only the upper fuselage crown strictly inside
                            // the A-20G pilot canopy sill (local mid.Y in (0.695, 0.850) -> world Y ~0.91..1.06,
                            // span < 0.365), leaving the entire exterior Olive Drab fuselage shoulder and
                            // aft Martin 250CE dorsal turret (local Y >= 1.00) 100% smooth and unbroken.
                            dropA20g = mid.Z >= -2.18f && mid.Z <= -1.03f
                                && mid.Y > 0.695f && mid.Y < 0.850f && span < 0.365f;
                        }
                        if (dropA20g)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "ju88-a4")
                    {
                        bool dropJu88 = false;
                        // Godot Z = -Blender Y, Godot Y = Blender Z.
                        // Cut only the stepped Kanzel greenhouse glazing/framing over the hero crew compartment
                        // (Blender Y in [1.16, 3.52]), keeping the beetle-eye NoseGlazing/NoseFrame, BolaGlass,
                        // rear dorsal gunner greenhouse (Blender Y < 1.16), and exterior fuselage shoulders 100% intact.
                        float noseCutoffY = mid.Z < -3.20f
                            ? 1.23f + Mathf.Max(0.0f, 3.50f + mid.Z) * 0.45f
                            : 1.18f;
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropJu88 = mid.Z >= -3.52f && mid.Z <= -1.16f && mid.Y > noseCutoffY;
                        }
                        else if (matName.Equals("dark", StringComparison.OrdinalIgnoreCase))
                        {
                            dropJu88 = mid.Z >= -3.52f && mid.Z <= -1.16f && span < 0.72f
                                && mid.Y > noseCutoffY - 0.02f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            // Cut only the top fuselage crown strictly inside the Kanzel sill (mid.Y > 1.33, span < 0.49)
                            // and the flat forward fuselage cap at Blender Y = 3.26 (Godot Z ~ -3.26) so the bombardier
                            // nose opens cleanly into the glazed beetle-eye nose while exterior shoulders stay 100% smooth.
                            float minY = Mathf.Min(a.Y, Mathf.Min(b.Y, c.Y));
                            bool roofCut = mid.Z >= -3.28f && mid.Z <= -1.17f && minY > 1.305f && span < 0.52f;
                            float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                            float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                            bool noseCapCut = minZ >= -3.275f && maxZ <= -3.245f && mid.Y > 0.80f && span < 0.56f;
                            dropJu88 = roofCut || noseCapCut;
                        }
                        if (dropJu88)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "b25j")
                    {
                        bool dropB25j = false;
                        // Godot Z = -Blender Y, Godot Y = Blender Z.
                        // Cut only the flight-deck windscreen/canopy glazing, exterior frames,
                        // roof CockpitWindow dark boxes, and quad-aligned upper fuselage shell
                        // above the razor-straight sill meridian (Blender Y in [2.128, 3.513]),
                        // leaving the glazed bombardier nose, dorsal turret, and exterior fuselage
                        // shoulders 100% smooth and unbroken.
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB25j = mid.Z >= -3.62f && mid.Z <= -2.00f && mid.Y > 0.72f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB25j = mid.Z >= -3.62f && mid.Z <= -1.99f && mid.Y > 0.72f;
                        }
                        else if (matName.Equals("dark", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB25j = mid.Z >= -3.15f && mid.Z <= -2.02f && mid.Y > 1.45f && span < 0.05f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                            float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                            bool aboveSill = a.Y >= B25jCockpitSillY(a.Z) - 0.015f
                                && b.Y >= B25jCockpitSillY(b.Z) - 0.015f
                                && c.Y >= B25jCockpitSillY(c.Z) - 0.015f;
                            dropB25j = minZ >= -3.520f && maxZ <= -2.120f && aboveSill;
                        }
                        if (dropB25j)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "b26b")
                    {
                        bool dropB26b = false;
                        // Godot Z = -Blender Y, Godot Y = Blender Z.
                        // Cut only the flight-deck bulbous greenhouse glazing, exterior canopy/windscreen
                        // frames, painted CockpitWindow side boxes, and quad-aligned upper fuselage crown
                        // above the razor-straight meridian j=19/23 (Blender Y in [1.436, 2.310]),
                        // leaving the bombardier nose glazing, package guns, nacelles, and exterior
                        // Olive Drab fuselage shoulders 100% smooth and unbroken.
                        if (matName.Equals("glass", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB26b = mid.Z >= -2.90f && mid.Z <= -1.30f && mid.Y > 0.90f;
                        }
                        else if (matName.Equals("frame", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB26b = mid.Z >= -2.90f && mid.Z <= -1.30f && mid.Y > 0.90f;
                        }
                        else if (matName.Equals("dark", StringComparison.OrdinalIgnoreCase))
                        {
                            dropB26b = mid.Z >= -2.45f && mid.Z <= -1.20f && mid.Y > 0.65f && span < 1.05f;
                        }
                        else if (matName.Equals("airframe", StringComparison.OrdinalIgnoreCase))
                        {
                            float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                            float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                            bool aboveSill = a.Y >= B26bCockpitSillY(a.Z) - 0.015f
                                && b.Y >= B26bCockpitSillY(b.Z) - 0.015f
                                && c.Y >= B26bCockpitSillY(c.Z) - 0.015f;
                            dropB26b = minZ >= -2.315f && maxZ <= -1.430f && aboveSill;
                        }
                        if (dropB26b)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "ar234-b2")
                    {
                        // Cut whole loft quads above the lower glazing sill meridian (Godot Z in
                        // [-4.94, -2.67]) using quad-invariant minY/minZ/maxZ bounds so the sill
                        // and aft bow cutaway seams stay razor-straight with zero sawtooth triangles.
                        float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                        float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                        float minY = Mathf.Min(a.Y, Mathf.Min(b.Y, c.Y));
                        if (minZ >= -4.94f && maxZ <= -2.67f
                            && minY > Ar234NoseSillY(0.5f * (minZ + maxZ)) - 0.045f)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "he111-h16")
                    {
                        // ExteriorSkin already ships with a razor-clean upper flight-deck opening.
                        // Drop only the internal wing carry-through box triangles crossing inside
                        // the flight-deck cabin (Blender Y in [0.65, 1.85], Z in [-0.92, -0.18],
                        // span < 0.985), leaving the exterior fuselage shoulders & wings 100% smooth.
                        float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                        float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                        float minAbsX = Mathf.Min(Mathf.Abs(a.X), Mathf.Min(Mathf.Abs(b.X), Mathf.Abs(c.X)));
                        if (minZ >= -1.85f && maxZ <= -0.65f
                            && mid.Y > -0.92f && mid.Y < -0.18f
                            && span < 0.985f && minAbsX < 0.85f)
                        {
                            continue;
                        }
                    }
                    else if (_aircraftId == "c47")
                    {
                        // ExteriorSkin already ships with a flight-deck cutout for s in [1.56, 2.90]
                        // (Blender Y in [4.10, 5.44]). Drop only the single nose strip right under
                        // the stepped V-pane windshield base (Blender Y in [5.35, 5.53], Z >= 0.96)
                        // so the lower windshield view is completely clear while the exterior nose,
                        // CockpitRoofCap, fuselage shoulders, wings & cabin stay 100% intact.
                        float minZ = Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z));
                        float maxZ = Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z));
                        if (minZ >= -5.535f && maxZ <= -5.345f && mid.Y >= 0.96f && span < 0.62f)
                        {
                            continue;
                        }
                    }
                    else
                    {
                        // The sliced exterior has coplanar closing faces down its centre.
                        bool centreCap = _aircraftId == "mosquito-fb6" && span < 0.001f
                            && Mathf.Max(a.Z, Mathf.Max(b.Z, c.Z)) > -1.69f
                            && Mathf.Min(a.Z, Mathf.Min(b.Z, c.Z)) < -0.31f;
                        if (centreCap || (roof.HasPoint(mid) && span < 0.62f))
                        {
                            continue;
                        }
                    }
                    retained.Add(indices[i]);
                    retained.Add(indices[i + 1]);
                    retained.Add(indices[i + 2]);
                }
                if (retained.Count == 0)
                {
                    continue;
                }
                arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                int outSurface = cutaway.GetSurfaceCount();
                cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
            }
            _twinCockpitSkin = cutaway;
        }
        if (_twinExteriorSkin is not null)
        {
            _twinSkin.Mesh = active ? _twinCockpitSkin : _twinExteriorSkin;
        }
    }

    private bool IsHe111Cutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _he111Cutaways.Count; i++)
        {
            if (_he111Cutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for He 111 H-16 stepless Bugkanzel exterior glazing, framing,
    /// and flight-deck placeholder hardware. Leaves chase/external views and all other aircraft untouched.</summary>
    private void SetHe111Cutaways(bool active)
    {
        for (int idx = 0; idx < _he111Cutaways.Count; idx++)
        {
            var entry = _he111Cutaways[idx];
            if (active && entry.Cockpit is null)
            {
                string nodeName = entry.Node.Name;
                Transform3D xform = entry.Node.Transform;
                Mesh source = entry.Exterior;
                var cutaway = new ArrayMesh();
                for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
                {
                    var arrays = source.SurfaceGetArrays(surface);
                    var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                    var retained = new List<int>(indices.Length);
                    for (int i = 0; i < indices.Length; i += 3)
                    {
                        Vector3 a = xform * vertices[indices[i]];
                        Vector3 b = xform * vertices[indices[i + 1]];
                        Vector3 c = xform * vertices[indices[i + 2]];
                        Vector3 mid = (a + b + c) / 3.0f;
                        float span = Mathf.Max(Mathf.Abs(a.X), Mathf.Max(Mathf.Abs(b.X), Mathf.Abs(c.X)));
                        bool drop = nodeName switch
                        {
                            "ExteriorGlass" => mid.Z <= -0.68f,
                            "ExteriorFrame" => mid.Z >= -4.34f && mid.Z <= -0.68f,
                            "ExteriorCockpitDark" => mid.Z <= -0.65f,
                            "ExteriorLeather" => mid.Z <= -0.65f,
                            "ExteriorExhaustBore" => mid.Z <= -0.65f && span < 1.20f,
                            "ExteriorMetalHub" => mid.Z <= -0.65f && span < 1.20f,
                            "ExteriorMetalStrut" => mid.Z >= -4.15f && mid.Z <= -0.65f && span < 1.20f,
                            _ => false,
                        };
                        if (drop)
                        {
                            continue;
                        }
                        retained.Add(indices[i]);
                        retained.Add(indices[i + 1]);
                        retained.Add(indices[i + 2]);
                    }
                    if (retained.Count == 0)
                    {
                        continue;
                    }
                    arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                    int outSurface = cutaway.GetSurfaceCount();
                    cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                    cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
                }
                entry = (entry.Node, entry.Exterior, cutaway);
                _he111Cutaways[idx] = entry;
            }
            entry.Node.Mesh = active ? entry.Cockpit : entry.Exterior;
        }
    }

    private bool IsC47Cutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _c47Cutaways.Count; i++)
        {
            if (_c47Cutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Douglas C-47A Skytrain flight-deck exterior glazing, framing,
    /// and flight-deck placeholder hardware (Blender Y >= 3.85 / Godot Z <= -3.85). Leaves all aft cabin
    /// windows, astrodome, cargo door, chase/external views, and all other aircraft 100% untouched.</summary>
    private void SetC47Cutaways(bool active)
    {
        for (int idx = 0; idx < _c47Cutaways.Count; idx++)
        {
            var entry = _c47Cutaways[idx];
            if (active && entry.Cockpit is null)
            {
                string nodeName = entry.Node.Name;
                Transform3D xform = entry.Node.Transform;
                Mesh source = entry.Exterior;
                var cutaway = new ArrayMesh();
                for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
                {
                    var arrays = source.SurfaceGetArrays(surface);
                    var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                    var retained = new List<int>(indices.Length);
                    for (int i = 0; i < indices.Length; i += 3)
                    {
                        Vector3 a = xform * vertices[indices[i]];
                        Vector3 b = xform * vertices[indices[i + 1]];
                        Vector3 c = xform * vertices[indices[i + 2]];
                        Vector3 mid = (a + b + c) / 3.0f;
                        bool drop = nodeName switch
                        {
                            "ExteriorGlass" => mid.Z <= -3.85f,
                            "ExteriorFrame" => mid.Z <= -3.85f,
                            "ExteriorCockpitDark" => mid.Z <= -3.85f,
                            "ExteriorDark" => mid.Z <= -3.85f && mid.Y >= 1.15f,
                            "ExteriorMetalHub" => mid.Z <= -3.85f && mid.Y >= 0.45f,
                            "ExteriorMetalStrut" => mid.Z <= -3.85f && mid.Y >= 0.45f,
                            _ => false,
                        };
                        if (drop)
                        {
                            continue;
                        }
                        retained.Add(indices[i]);
                        retained.Add(indices[i + 1]);
                        retained.Add(indices[i + 2]);
                    }
                    if (retained.Count == 0)
                    {
                        continue;
                    }
                    arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                    int outSurface = cutaway.GetSurfaceCount();
                    cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                    cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
                }
                entry = (entry.Node, entry.Exterior, cutaway);
                _c47Cutaways[idx] = entry;
            }
            entry.Node.Mesh = active ? entry.Cockpit : entry.Exterior;
        }
    }

    private bool IsB17gCutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _b17gCutaways.Count; i++)
        {
            if (_b17gCutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Boeing B-17G Flying Fortress flight-deck exterior glazing, framing,
    /// and flight-deck placeholder hardware (Blender Y in [1.80, 3.60] / Godot Z in [-3.60, -1.80], |X| <= 1.16).
    /// Leaves the blown bombardier nose/Norden bombsight, all 4 Wright Cyclone engine nacelles/hubs/pushrods,
    /// chin/dorsal/ball/waist/tail turrets, cabin windows, chase/external views, and all other aircraft 100% untouched.</summary>
    private void SetB17gCutaways(bool active)
    {
        for (int idx = 0; idx < _b17gCutaways.Count; idx++)
        {
            var entry = _b17gCutaways[idx];
            if (active && entry.Cockpit is null)
            {
                string nodeName = entry.Node.Name;
                Transform3D xform = entry.Node.Transform;
                Mesh source = entry.Exterior;
                var cutaway = new ArrayMesh();
                for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
                {
                    var arrays = source.SurfaceGetArrays(surface);
                    var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                    var retained = new List<int>(indices.Length);
                    for (int i = 0; i < indices.Length; i += 3)
                    {
                        Vector3 a = xform * vertices[indices[i]];
                        Vector3 b = xform * vertices[indices[i + 1]];
                        Vector3 c = xform * vertices[indices[i + 2]];
                        Vector3 mid = (a + b + c) / 3.0f;
                        bool inDeckBand = mid.Z >= -3.60f && mid.Z <= -1.80f && Mathf.Abs(mid.X) <= 1.16f;
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorDark" => true,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
                            "ExteriorMetalStrut" => true,
                            _ => false,
                        };
                        if (drop)
                        {
                            continue;
                        }
                        retained.Add(indices[i]);
                        retained.Add(indices[i + 1]);
                        retained.Add(indices[i + 2]);
                    }
                    if (retained.Count == 0)
                    {
                        continue;
                    }
                    arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                    int outSurface = cutaway.GetSurfaceCount();
                    cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                    cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
                }
                entry = (entry.Node, entry.Exterior, cutaway);
                _b17gCutaways[idx] = entry;
            }
            entry.Node.Mesh = active ? entry.Cockpit : entry.Exterior;
        }
    }

    private bool IsB24jCutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _b24jCutaways.Count; i++)
        {
            if (_b24jCutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Consolidated B-24J Liberator flight-deck exterior glazing, framing,
    /// and flight-deck placeholder hardware (Blender Y in [2.62, 4.36] / Godot Z in [-4.36, -2.62], |X| <= 1.15,
    /// Blender Z / Godot Y >= 0.45). Leaves the Emerson nose turret, Martin dorsal turret, ball/waist/tail turrets,
    /// all 4 Pratt & Whitney R-1830-65 Twin Wasps, nose wheel well, chase/external views, and all other aircraft
    /// 100% untouched.</summary>
    private void SetB24jCutaways(bool active)
    {
        for (int idx = 0; idx < _b24jCutaways.Count; idx++)
        {
            var entry = _b24jCutaways[idx];
            if (active && entry.Cockpit is null)
            {
                string nodeName = entry.Node.Name;
                Transform3D xform = entry.Node.Transform;
                Mesh source = entry.Exterior;
                var cutaway = new ArrayMesh();
                for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
                {
                    var arrays = source.SurfaceGetArrays(surface);
                    var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                    var retained = new List<int>(indices.Length);
                    for (int i = 0; i < indices.Length; i += 3)
                    {
                        Vector3 a = xform * vertices[indices[i]];
                        Vector3 b = xform * vertices[indices[i + 1]];
                        Vector3 c = xform * vertices[indices[i + 2]];
                        Vector3 mid = (a + b + c) / 3.0f;
                        bool inDeckBand = mid.Z >= -4.36f && mid.Z <= -2.62f && Mathf.Abs(mid.X) <= 1.15f && mid.Y >= 0.45f;
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
                            _ => false,
                        };
                        if (drop)
                        {
                            continue;
                        }
                        retained.Add(indices[i]);
                        retained.Add(indices[i + 1]);
                        retained.Add(indices[i + 2]);
                    }
                    if (retained.Count == 0)
                    {
                        continue;
                    }
                    arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                    int outSurface = cutaway.GetSurfaceCount();
                    cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                    cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
                }
                entry = (entry.Node, entry.Exterior, cutaway);
                _b24jCutaways[idx] = entry;
            }
            entry.Node.Mesh = active ? entry.Cockpit : entry.Exterior;
        }
    }

    private bool IsLancasterCutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _lancasterCutaways.Count; i++)
        {
            if (_lancasterCutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Avro Lancaster B Mk I flight-deck exterior glazing, framing,
    /// and flight-deck placeholder hardware (Blender Y in [1.24, 4.95] / Godot Z in [-4.95, -1.24],
    /// |X| <= 1.05, Blender Z / Godot Y >= 0.72). Leaves the FN.5 nose turret, bomb-aimer nose blister,
    /// astrodome, H2S radome, FN.50 dorsal turret, FN.20 tail turret, fuselage side windows, all 4 Merlin
    /// engines/props, chase/external views, and all other aircraft 100% untouched.</summary>
    private void SetLancasterCutaways(bool active)
    {
        for (int idx = 0; idx < _lancasterCutaways.Count; idx++)
        {
            var entry = _lancasterCutaways[idx];
            if (active && entry.Cockpit is null)
            {
                string nodeName = entry.Node.Name;
                Transform3D xform = entry.Node.Transform;
                Mesh source = entry.Exterior;
                var cutaway = new ArrayMesh();
                for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
                {
                    var arrays = source.SurfaceGetArrays(surface);
                    var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                    var retained = new List<int>(indices.Length);
                    for (int i = 0; i < indices.Length; i += 3)
                    {
                        Vector3 a = xform * vertices[indices[i]];
                        Vector3 b = xform * vertices[indices[i + 1]];
                        Vector3 c = xform * vertices[indices[i + 2]];
                        Vector3 mid = (a + b + c) / 3.0f;
                        bool inDeckBand = mid.Z >= -4.95f && mid.Z <= -1.24f && Mathf.Abs(mid.X) <= 1.05f && mid.Y >= 0.72f;
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorDark" => true,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
                            "ExteriorMetalStrut" => true,
                            _ => false,
                        };
                        if (drop)
                        {
                            continue;
                        }
                        retained.Add(indices[i]);
                        retained.Add(indices[i + 1]);
                        retained.Add(indices[i + 2]);
                    }
                    if (retained.Count == 0)
                    {
                        continue;
                    }
                    arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                    int outSurface = cutaway.GetSurfaceCount();
                    cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                    cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
                }
                entry = (entry.Node, entry.Exterior, cutaway);
                _lancasterCutaways[idx] = entry;
            }
            entry.Node.Mesh = active ? entry.Cockpit : entry.Exterior;
        }
    }

    private bool IsHalifaxCutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _halifaxCutaways.Count; i++)
        {
            if (_halifaxCutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Handley Page Halifax B Mk III flight-deck exterior glazing,
    /// framing, and flight-deck placeholder hardware (Blender Y in [3.52, 5.15] / Godot Z in [-5.15, -3.52],
    /// |X| <= 0.86, Blender Z / Godot Y >= 0.44, excluding the aft astrodome above Z = 1.30 for Y <= 3.76).
    /// Leaves the frameless Perspex nose, astrodome, H2S Mk III radome, Boulton Paul dorsal &amp; tail turrets,
    /// fuselage windows, all 4 Bristol Hercules radials/props, chase/external views, and all other aircraft
    /// 100% untouched.</summary>
    private void SetHalifaxCutaways(bool active)
    {
        for (int idx = 0; idx < _halifaxCutaways.Count; idx++)
        {
            var entry = _halifaxCutaways[idx];
            if (active && entry.Cockpit is null)
            {
                string nodeName = entry.Node.Name;
                Transform3D xform = entry.Node.Transform;
                Mesh source = entry.Exterior;
                var cutaway = new ArrayMesh();
                for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
                {
                    var arrays = source.SurfaceGetArrays(surface);
                    var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                    var retained = new List<int>(indices.Length);
                    for (int i = 0; i < indices.Length; i += 3)
                    {
                        Vector3 a = xform * vertices[indices[i]];
                        Vector3 b = xform * vertices[indices[i + 1]];
                        Vector3 c = xform * vertices[indices[i + 2]];
                        Vector3 mid = (a + b + c) / 3.0f;
                        bool inDeckBand = mid.Z >= -5.15f && mid.Z <= -3.52f
                            && Mathf.Abs(mid.X) <= 0.86f && mid.Y >= 0.44f
                            && (mid.Z <= -3.76f || mid.Y <= 1.30f);
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorDark" => true,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
                            "ExteriorMetalStrut" => true,
                            _ => false,
                        };
                        if (drop)
                        {
                            continue;
                        }
                        retained.Add(indices[i]);
                        retained.Add(indices[i + 1]);
                        retained.Add(indices[i + 2]);
                    }
                    if (retained.Count == 0)
                    {
                        continue;
                    }
                    arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                    int outSurface = cutaway.GetSurfaceCount();
                    cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                    cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
                }
                entry = (entry.Node, entry.Exterior, cutaway);
                _halifaxCutaways[idx] = entry;
            }
            entry.Node.Mesh = active ? entry.Cockpit : entry.Exterior;
        }
    }

    private bool IsJu52Cutaway(MeshInstance3D mesh)
    {
        for (int i = 0; i < _ju52Cutaways.Count; i++)
        {
            if (_ju52Cutaways[i].Node == mesh)
            {
                return true;
            }
        }
        return false;
    }

    /// <summary>Cockpit-only cutaway for Junkers Ju 52/3m stepped flight-deck exterior glazing,
    /// framing, and flight-deck placeholder hardware (Blender Y in [1.55, 2.92] / Godot Z in [-2.92, -1.55],
    /// |X| <= 0.78, Blender Z / Godot Y in [0.54, 1.72], with ExteriorDark capped at Y <= 1.56 so roof aerials
    /// remain intact). Leaves the nose BMW 132A-3 radial engine &amp; cowling, wing radials, cabin windows,
    /// cargo/crew doors, dorsal B-Stand MG 15 gunner ring &amp; windscreen, chase/external views, and all other
    /// aircraft 100% untouched.</summary>
    private void SetJu52Cutaways(bool active)
    {
        for (int idx = 0; idx < _ju52Cutaways.Count; idx++)
        {
            var entry = _ju52Cutaways[idx];
            if (active && entry.Cockpit is null)
            {
                string nodeName = entry.Node.Name;
                Transform3D xform = entry.Node.Transform;
                Mesh source = entry.Exterior;
                var cutaway = new ArrayMesh();
                for (int surface = 0; surface < source.GetSurfaceCount(); surface++)
                {
                    var arrays = source.SurfaceGetArrays(surface);
                    var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                    var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
                    var retained = new List<int>(indices.Length);
                    for (int i = 0; i < indices.Length; i += 3)
                    {
                        Vector3 a = xform * vertices[indices[i]];
                        Vector3 b = xform * vertices[indices[i + 1]];
                        Vector3 c = xform * vertices[indices[i + 2]];
                        Vector3 mid = (a + b + c) / 3.0f;
                        bool inDeckBand = mid.Z >= -2.92f && mid.Z <= -1.55f
                            && Mathf.Abs(mid.X) <= 0.78f
                            && mid.Y >= 0.54f && mid.Y <= 1.72f;
                        bool drop = inDeckBand && nodeName switch
                        {
                            "ExteriorGlass" => true,
                            "ExteriorOpticalGlass" => true,
                            "ExteriorFrame" => true,
                            "ExteriorCockpitDark" => true,
                            "ExteriorDark" => mid.Y <= 1.56f,
                            "ExteriorLeather" => true,
                            "ExteriorMetalHub" => true,
                            "ExteriorMetalStrut" => true,
                            _ => false,
                        };
                        if (drop)
                        {
                            continue;
                        }
                        retained.Add(indices[i]);
                        retained.Add(indices[i + 1]);
                        retained.Add(indices[i + 2]);
                    }
                    if (retained.Count == 0)
                    {
                        continue;
                    }
                    arrays[(int)Mesh.ArrayType.Index] = retained.ToArray();
                    int outSurface = cutaway.GetSurfaceCount();
                    cutaway.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
                    cutaway.SurfaceSetMaterial(outSurface, source.SurfaceGetMaterial(surface));
                }
                entry = (entry.Node, entry.Exterior, cutaway);
                _ju52Cutaways[idx] = entry;
            }
            entry.Node.Mesh = active ? entry.Cockpit : entry.Exterior;
        }
    }

    /// <summary>Piecewise-linear lower glazing sill height (Godot Y) along the Ar 234 B-2 nose (Godot Z).</summary>
    private static float Ar234NoseSillY(float zGodot)
    {
        // Matches ExteriorGlass lower edge (Blender Y = -zGodot -> Z_sill):
        // (-2.63, -0.036), (-3.09, -0.035), (-3.55, -0.059), (-4.01, -0.044), (-4.47, -0.171), (-4.93, -0.348)
        float y = -zGodot;
        if (y <= 2.63f) return -0.036f;
        if (y <= 3.09f) return Mathf.Lerp(-0.036f, -0.035f, (y - 2.63f) / 0.46f);
        if (y <= 3.55f) return Mathf.Lerp(-0.035f, -0.059f, (y - 3.09f) / 0.46f);
        if (y <= 4.01f) return Mathf.Lerp(-0.059f, -0.044f, (y - 3.55f) / 0.46f);
        if (y <= 4.47f) return Mathf.Lerp(-0.044f, -0.171f, (y - 4.01f) / 0.46f);
        if (y <= 4.93f) return Mathf.Lerp(-0.171f, -0.348f, (y - 4.47f) / 0.46f);
        return -0.348f;
    }

    /// <summary>Piecewise-linear side-window and windscreen sill height (Godot Y) along the B-25J flight deck (Godot Z).</summary>
    private static float B25jCockpitSillY(float zGodot)
    {
        // Matches exact ExteriorStatic fuselage ring meridian [j=0/8] (Blender Y = -zGodot -> Z_sill):
        // (2.128..2.919, ~0.994..1.004), (3.117, 0.968), (3.315, 0.882), (3.513, 0.778)
        float y = -zGodot;
        if (y <= 2.919f) return 0.994f;
        if (y <= 3.117f) return Mathf.Lerp(0.994f, 0.968f, (y - 2.919f) / 0.198f);
        if (y <= 3.315f) return Mathf.Lerp(0.968f, 0.882f, (y - 3.117f) / 0.198f);
        if (y <= 3.513f) return Mathf.Lerp(0.882f, 0.778f, (y - 3.315f) / 0.198f);
        return 0.778f;
    }

    /// <summary>Piecewise-linear upper fuselage shoulder sill height (Godot Y) along the B-26B flight deck (Godot Z).</summary>
    private static float B26bCockpitSillY(float zGodot)
    {
        // Matches exact ExteriorStatic fuselage ring meridian [j=18/24] (Blender Y = -zGodot -> Z_sill, |X| ~ 0.823):
        // (1.436, 0.902), (1.654, 0.898), (1.873, 0.891), (2.091, 0.886), (2.310, 0.874)
        float y = -zGodot;
        if (y <= 1.436f) return 0.902f;
        if (y <= 1.654f) return Mathf.Lerp(0.902f, 0.898f, (y - 1.436f) / 0.218f);
        if (y <= 1.873f) return Mathf.Lerp(0.898f, 0.891f, (y - 1.654f) / 0.219f);
        if (y <= 2.091f) return Mathf.Lerp(0.891f, 0.886f, (y - 1.873f) / 0.218f);
        if (y <= 2.310f) return Mathf.Lerp(0.886f, 0.874f, (y - 2.091f) / 0.219f);
        return 0.874f;
    }
}
