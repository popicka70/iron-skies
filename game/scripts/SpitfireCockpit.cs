using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game;

/// <summary>Render-only sensors and material bindings for the LF IX instrument fit.</summary>
internal sealed class SpitfireCockpit : IShowcaseHeroCockpit, IMirrorHostCockpit
{
    private const uint CockpitBounceLayer = 1u << 19;
    private static readonly StringName HorizonPitchParam = "pitch";
    private static readonly StringName HorizonRollParam = "roll";
    private static readonly StringName MirrorTexParam = "mirror_tex";
    // Aft-facing mirror camera positioned just above the canopy crown (Y = +1.00 m, Z = -0.32 m)
    // looking straight aft (+Z, +1 deg up) so the Spitfire tail fin/rudder, horizontal tailplanes,
    // six o'clock horizon/sky, and trailing wingmen/bandits all read cleanly in the 3:1 mirror.
    private static readonly Transform3D MirrorCameraLocalTransform = new(
        Basis.FromEuler(new Vector3(Mathf.DegToRad(1.0f), Mathf.Pi, 0.0f)),
        new Vector3(0.0f, 1.00f, -0.32f));
    private static readonly double[] AirspeedMarks = [40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480];
    private static readonly float[] AirspeedAngles = [-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150];
    private const double FeetPerMeter = 3.280839895;

    private readonly Dictionary<string, Node3D> _moving;
    private readonly ShaderMaterial _horizon;
    private readonly Vector3 _slipCenter;
    private readonly MeshInstance3D _hoodPane;
    private readonly Vector3 _hoodPaneRest;
    private readonly Node3D? _hoodFrame;
    private readonly Vector3 _hoodFrameRest;
    private readonly Node3D? _controlColumn;
    private readonly Node3D? _spadeGrip;
    private readonly Node3D? _pedalLeft;
    private readonly Node3D? _pedalRight;
    private readonly Vector3 _pedalLeftRest;
    private readonly Vector3 _pedalRightRest;
    private readonly Node3D? _throttleLever;
    private readonly Node3D? _propLever;
    private readonly Node3D? _mixtureLever;
    private readonly Node3D? _elevatorTrimWheel;
    private readonly Node3D? _rudderTrimWheel;
    private readonly Node3D? _needleElevTrim;
    private readonly Node3D? _chassisSelector;
    private readonly Node3D? _flapLever;
    private readonly StandardMaterial3D? _gearUpLampMat;
    private readonly StandardMaterial3D? _gearDownLampMat;
    private readonly SubViewport? _mirrorViewport;
    private readonly Camera3D? _mirrorCamera;
    private readonly CockpitLightingRig _lightingRig;
    private readonly CanopyWeatherRig _weatherRig;
    private readonly ShaderMaterial[] _canopyGlassMaterials;
    private int _lastCanopyAtmosphereRevision;
    private int _lastGearLampState = -1;
    private bool _cockpitActive = true;
    /// <summary>Diagnostic (<c>--no-cockpit-mirror</c>, spec 0038): never render the rear-view mirror.</summary>
    internal static bool MirrorDisabledForDiagnostics { get; set; }

    private bool _mirrorForceImmediate = true;
    private double _mirrorAccumulatorSec;
    // Corners of the mirror glass box in Root space and their camera-space scratch (spec 0038
    // off-screen skip; preallocated, no per-frame allocation).
    private readonly Vector3[] _mirrorGlassCorners = new Vector3[8];
    private readonly double[] _mirrorCornerScratch = new double[24];
    private bool _hasMirrorGlassCorners;
    private RearViewMirrorRig? _mirrorRig;

    private SpitfireCockpit(
        Node3D root,
        Dictionary<string, Node3D> moving,
        ShaderMaterial horizon,
        MeshInstance3D hoodPane,
        Node3D? hoodFrame,
        Node3D? controlColumn,
        Node3D? spadeGrip,
        Node3D? pedalLeft,
        Node3D? pedalRight,
        Node3D? throttleLever,
        Node3D? propLever,
        Node3D? mixtureLever,
        Node3D? elevatorTrimWheel,
        Node3D? rudderTrimWheel,
        Node3D? needleElevTrim,
        Node3D? chassisSelector,
        Node3D? flapLever,
        StandardMaterial3D? gearUpLampMat,
        StandardMaterial3D? gearDownLampMat,
        SubViewport? mirrorViewport,
        Camera3D? mirrorCamera,
        CockpitLightingRig lightingRig,
        CanopyWeatherRig weatherRig,
        ShaderMaterial[] canopyGlassMaterials)
    {
        Root = root;
        _moving = moving;
        _horizon = horizon;
        _slipCenter = moving["SlipBall"].Position;
        _hoodPane = hoodPane;
        _hoodPaneRest = hoodPane.Position;
        _hoodFrame = hoodFrame;
        _hoodFrameRest = hoodFrame?.Position ?? Vector3.Zero;
        _controlColumn = controlColumn;
        _spadeGrip = spadeGrip;
        _pedalLeft = pedalLeft;
        _pedalRight = pedalRight;
        _pedalLeftRest = pedalLeft?.Position ?? Vector3.Zero;
        _pedalRightRest = pedalRight?.Position ?? Vector3.Zero;
        _throttleLever = throttleLever;
        _propLever = propLever;
        _mixtureLever = mixtureLever;
        _elevatorTrimWheel = elevatorTrimWheel;
        _rudderTrimWheel = rudderTrimWheel;
        _needleElevTrim = needleElevTrim;
        _chassisSelector = chassisSelector;
        _flapLever = flapLever;
        _gearUpLampMat = gearUpLampMat;
        _gearDownLampMat = gearDownLampMat;
        _mirrorViewport = mirrorViewport;
        _mirrorCamera = mirrorCamera;
        _lightingRig = lightingRig;
        _weatherRig = weatherRig;
        _canopyGlassMaterials = canopyGlassMaterials;
        _lastCanopyAtmosphereRevision = World.SkyAtmosphereModel.CurrentRevision;
    }

    public Node3D Root { get; }

    public static SpitfireCockpit? Load(Node3D parent, string path)
    {
        if (ResourceLoader.Load<PackedScene>(path) is not PackedScene packed)
        {
            GD.PushError($"[cockpit] Could not load {path}; retaining legacy panel.");
            return null;
        }

        Node3D root = packed.Instantiate<Node3D>();
        var moving = new Dictionary<string, Node3D>();
        foreach (string name in new[]
        {
            "NeedleAirspeed", "NeedleAltitude", "NeedleAltitudeThousands", "NeedleClimb",
            "NeedleTurn", "SlipBall", "DirectionCard", "CompassCard", "NeedleRpm",
            "NeedleBoost", "NeedleCoolant", "NeedleOilTemp", "NeedleFuel",
        })
        {
            if (root.FindChild(name, true, false) is not Node3D node)
            {
                GD.PushError($"[cockpit] {path} is missing {name}; retaining legacy panel.");
                root.Free();
                return null;
            }
            if (node is GeometryInstance3D geometry)
            {
                geometry.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            }
            moving.Add(name, node);
        }

        if (root.FindChild("HorizonBall", true, false) is not MeshInstance3D horizonMesh
            || root.FindChild("CockpitStructure", true, false) is not MeshInstance3D structure
            || root.FindChild("HoodPane", true, false) is not MeshInstance3D hood
            || root.FindChild("ArmourPane", true, false) is not MeshInstance3D armour
            || root.FindChild("ReflectorPane", true, false) is not MeshInstance3D reflector)
        {
            GD.PushError($"[cockpit] {path} is missing a glazing or panel mesh; retaining legacy panel.");
            root.Free();
            return null;
        }

        var horizon = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/cockpit_horizon.gdshader") };
        horizonMesh.MaterialOverride = horizon;
        horizonMesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        Texture2D? localRefl = ResourceLoader.Load<Texture2D>(
            "res://assets/aircraft/spitfire-mk9/model/textures/spitfire_canopy_refl_int.png");
        ShaderMaterial hoodMat = SetSpitfireShowcaseGlass(hood, baseOpacity: 0.010f, fresnelGain: 0.32f, envRefl: 0.48f, roughness: 0.036f, edgeStrength: 0.0f, grimeStrength: 0.014f, reflector: false, priority: 0, localRefl: localRefl, localReflStrength: 0.90f);
        ShaderMaterial armourMat = SetSpitfireShowcaseGlass(armour, baseOpacity: 0.014f, fresnelGain: 0.34f, envRefl: 0.40f, roughness: 0.028f, edgeStrength: 0.32f, grimeStrength: 0.010f, reflector: false, priority: 1, localRefl: localRefl, localReflStrength: 0.55f);
        ShaderMaterial reflectorMat = SetSpitfireShowcaseGlass(reflector, baseOpacity: 0.004f, fresnelGain: 0.055f, envRefl: 0.14f, roughness: 0.020f, edgeStrength: 0.36f, grimeStrength: 0.0f, reflector: true, priority: 2, localRefl: null, localReflStrength: 0.0f);
        var canopyGlassList = new List<ShaderMaterial>(5) { hoodMat, armourMat, reflectorMat };
        // Exterior-facing canopy panes only (ReflectorPane and interior GaugeGlazing stay strictly dry).
        var weatherGlassList = new List<ShaderMaterial>(3) { hoodMat, armourMat };
        if (root.FindChild("QuarterPanes", true, false) is MeshInstance3D quarter)
        {
            ShaderMaterial quarterMat = SetSpitfireShowcaseGlass(quarter, baseOpacity: 0.012f, fresnelGain: 0.34f, envRefl: 0.52f, roughness: 0.040f, edgeStrength: 0.0f, grimeStrength: 0.018f, reflector: false, priority: 0, localRefl: localRefl, localReflStrength: 0.92f);
            canopyGlassList.Add(quarterMat);
            weatherGlassList.Add(quarterMat);
        }
        if (root.FindChild("GaugeGlazing", true, false) is MeshInstance3D gauges)
        {
            canopyGlassList.Add(SetSpitfireShowcaseGlass(gauges, baseOpacity: 0.012f, fresnelGain: 0.24f, envRefl: 0.34f, roughness: 0.025f, edgeStrength: 0.0f, grimeStrength: 0.005f, reflector: false, priority: 1, localRefl: localRefl, localReflStrength: 0.40f));
        }
        SetSpitfireShowcaseFinishes(structure);
        Node3D? hoodFrame = BindAnimatedControl(root, "CockpitHoodFrame");
        Node3D? controlColumn = BindAnimatedControl(root, "ControlColumn");
        Node3D? spadeGrip = BindAnimatedControl(root, "SpadeGrip");
        Node3D? pedalLeft = BindAnimatedControl(root, "RudderPedalLeft");
        Node3D? pedalRight = BindAnimatedControl(root, "RudderPedalRight");
        Node3D? throttleLever = BindAnimatedControl(root, "ThrottleLever");
        Node3D? propLever = BindAnimatedControl(root, "PropLever");
        Node3D? mixtureLever = BindAnimatedControl(root, "MixtureLever");
        Node3D? elevatorTrimWheel = BindAnimatedControl(root, "ElevatorTrimWheel");
        Node3D? rudderTrimWheel = BindAnimatedControl(root, "RudderTrimWheel");
        Node3D? needleElevTrim = root.FindChild("NeedleElevTrim", true, false) as Node3D;
        if (needleElevTrim is GeometryInstance3D trimNeedleGeom)
        {
            trimNeedleGeom.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        }
        Node3D? chassisSelector = BindAnimatedControl(root, "ChassisSelector");
        Node3D? flapLever = BindAnimatedControl(root, "FlapLever");
        StandardMaterial3D? gearUpLampMat = BindGearLamp(root, "GearLampUp", new Color(1.0f, 0.28f, 0.14f), 3.4f);
        StandardMaterial3D? gearDownLampMat = BindGearLamp(root, "GearLampDown", new Color(0.22f, 1.0f, 0.34f), 3.0f);
        (SubViewport? mirrorViewport, Camera3D? mirrorCamera, MeshInstance3D? mirrorPane) = BindRearViewMirror(root);
        CockpitLightingRig lightingRig = AddSpitfireSkyBounce(root, hood, armour, reflector, mirrorPane);
        root.Name = "CockpitInteriorHero";
        parent.AddChild(root);
        GD.Print("[cockpit] Spitfire LF IX 3D panel active");
        (float eyeX, float eyeY, float eyeZ) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum("spitfire-mk9");
        var cockpit = new SpitfireCockpit(
            root, moving, horizon,
            hood, hoodFrame,
            controlColumn, spadeGrip,
            pedalLeft, pedalRight,
            throttleLever, propLever, mixtureLever,
            elevatorTrimWheel, rudderTrimWheel, needleElevTrim,
            chassisSelector, flapLever,
            gearUpLampMat, gearDownLampMat,
            mirrorViewport, mirrorCamera,
            lightingRig,
            new CanopyWeatherRig(
                weatherGlassList.ToArray(),
                new Vector3(eyeX, eyeY, eyeZ),
                updatePassiveLightColor: false),
            canopyGlassList.ToArray());
        if (mirrorPane is not null && mirrorViewport is not null)
        {
            MirrorGlassCorners(root, mirrorPane, cockpit._mirrorGlassCorners);
            cockpit._hasMirrorGlassCorners = true;
            cockpit._mirrorRig = mirrorCamera is null ? null : new RearViewMirrorRig(mirrorViewport, mirrorCamera);
            root.AddChild(CockpitMirrorDriver.Create(cockpit));
        }
        return cockpit;
    }

    /// <summary>Corners of the mirror glass mesh's bounding box in <paramref name="root"/> space.</summary>
    internal static void MirrorGlassCorners(Node3D root, MeshInstance3D pane, Vector3[] corners)
    {
        Transform3D paneToRoot = Transform3D.Identity;
        for (Node? node = pane; node is not null && node != root; node = node.GetParent())
        {
            if (node is Node3D node3D)
            {
                paneToRoot = node3D.Transform * paneToRoot;
            }
        }
        Aabb box = pane.GetAabb();
        for (int i = 0; i < 8; i++)
        {
            corners[i] = paneToRoot * box.GetEndpoint(i);
        }
    }

    internal static (SubViewport? Viewport, Camera3D? Camera, MeshInstance3D? Pane) BindRearViewMirror(Node3D root)
    {
        if (root.FindChild("MirrorPane", true, false) is not MeshInstance3D pane)
        {
            return (null, null, null);
        }

        // Low-resolution 3:1 SubViewport (192x64 = 1.3% of 1280x720) updated at 15 Hz only
        // while in cockpit view; disabled immediately outside cockpit view.
        var viewport = new SubViewport
        {
            Name = "RearViewMirrorViewport",
            Size = new Vector2I(192, 64),
            OwnWorld3D = false,
            RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled,
            RenderTargetClearMode = SubViewport.ClearMode.Always,
            Msaa3D = Viewport.Msaa.Disabled,
            ScreenSpaceAA = Viewport.ScreenSpaceAAEnum.Disabled,
            UseTaa = false,
            PositionalShadowAtlasSize = 0,
            MeshLodThreshold = 4.0f,
        };
        var camera = new Camera3D
        {
            Name = "RearViewMirrorCamera",
            Fov = 28.0f,
            Near = 0.90f,
            Far = 60_000.0f,
            Current = true,
        };
        viewport.AddChild(camera);
        root.AddChild(viewport);

        var mirrorMat = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/spitfire_cockpit_mirror.gdshader"),
            ResourceName = "spitfire_rear_view_mirror",
        };
        mirrorMat.SetShaderParameter(MirrorTexParam, viewport.GetTexture());
        pane.MaterialOverride = mirrorMat;
        pane.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        return (viewport, camera, pane);
    }

    public void SetActive(bool active)
    {
        _cockpitActive = active;
        if (!active)
        {
            Root.Position = Vector3.Zero;
            _mirrorAccumulatorSec = 0.0;
            if (_mirrorViewport is not null)
            {
                _mirrorViewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;
            }
        }
        else
        {
            _mirrorForceImmediate = true;
        }
    }

    public void SetPanelOffset(Vector3 offset)
    {
        Root.Position = _cockpitActive && Root.Visible ? offset : Vector3.Zero;
    }

    public void SetCanopySlideOffset(float aftMeters)
    {
        _hoodPane.Position = _hoodPaneRest + new Vector3(0.0f, 0.0f, aftMeters);
        if (_hoodFrame is not null)
        {
            _hoodFrame.Position = _hoodFrameRest + new Vector3(0.0f, 0.0f, aftMeters);
        }
    }

    internal static StandardMaterial3D? BindGearLamp(Node3D root, string name, Color emissionColor, float energy)
    {
        if (root.FindChild(name, true, false) is not MeshInstance3D mesh || mesh.Mesh is null)
        {
            return null;
        }
        Texture2D? atlasTex = (mesh.Mesh.SurfaceGetMaterial(0) as BaseMaterial3D)?.AlbedoTexture;
        var mat = new StandardMaterial3D
        {
            AlbedoTexture = atlasTex,
            AlbedoColor = new Color(0.24f, 0.24f, 0.24f),
            Roughness = 0.28f,
            EmissionEnabled = false,
            Emission = emissionColor,
            EmissionTexture = atlasTex,
            EmissionOperator = BaseMaterial3D.EmissionOperatorEnum.Multiply,
            EmissionEnergyMultiplier = energy,
        };
        mesh.MaterialOverride = mat;
        mesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        return mat;
    }

    internal static Node3D? BindAnimatedControl(Node3D root, string name, bool applyShowcaseFinishes = true)
    {
        if (root.FindChild(name, true, false) is not Node3D node)
        {
            return null;
        }
        if (applyShowcaseFinishes && node is MeshInstance3D mesh)
        {
            SetSpitfireShowcaseFinishes(mesh);
        }
        return node;
    }

    internal sealed class CockpitLightingRig
    {
        private static readonly StringName HorizonNightColorParam = new("night_lume_color");
        private static readonly StringName HorizonNightEnergyParam = new("night_lume_energy");

        private readonly OmniLight3D _bounceLight;
        private readonly SpotLight3D _floodLight;
        private readonly SpitfireCockpitMotionModel.NightRgb _dayBounceColor;
        private readonly float _dayBounceEnergy;
        private readonly float _floodEnergyScale;
        private readonly SpitfireCockpitMotionModel.CockpitNightLightingProfile _profile;
        private readonly StandardMaterial3D[] _dialMaterials;
        private readonly StandardMaterial3D[] _needleMaterials;
        private readonly ShaderMaterial? _horizonMaterial;
        private readonly MeshInstance3D? _reflectorMesh;
        private readonly ShaderMaterial? _reflectorMaterial;
        private float _lastSunElevation = float.NaN;
        private int _lastReflectorAtmoRevision = -1;

        public CockpitLightingRig(
            OmniLight3D bounceLight,
            SpotLight3D floodLight,
            Color dayBounceColor,
            float dayBounceEnergy,
            SpitfireCockpitMotionModel.CockpitNightLightingProfile profile,
            float floodEnergyScale,
            StandardMaterial3D[] dialMaterials,
            StandardMaterial3D[] needleMaterials,
            ShaderMaterial? horizonMaterial,
            MeshInstance3D? reflectorMesh)
        {
            _bounceLight = bounceLight;
            _floodLight = floodLight;
            _dayBounceColor = new SpitfireCockpitMotionModel.NightRgb(dayBounceColor.R, dayBounceColor.G, dayBounceColor.B);
            _dayBounceEnergy = dayBounceEnergy;
            _floodEnergyScale = floodEnergyScale;
            _profile = profile;
            _dialMaterials = dialMaterials;
            _needleMaterials = needleMaterials;
            _horizonMaterial = horizonMaterial;
            _reflectorMesh = reflectorMesh;
            _reflectorMaterial = reflectorMesh?.MaterialOverride as ShaderMaterial;
            Update(World.SkyAtmosphereModel.Current.SunElevationDegrees);
        }

        public void Update(float sunElevationDegrees)
        {
            if (_reflectorMaterial is not null)
            {
                int atmoRev = World.SkyAtmosphereModel.CurrentRevision;
                if (_lastReflectorAtmoRevision != atmoRev)
                {
                    _lastReflectorAtmoRevision = atmoRev;
                    World.SkyAtmosphereApplier.ApplyToCanopyMaterial(_reflectorMaterial);
                }
            }

            if (float.IsFinite(_lastSunElevation)
                && MathF.Abs(sunElevationDegrees - _lastSunElevation) < 0.15f)
            {
                return;
            }

            _lastSunElevation = sunElevationDegrees;
            SpitfireCockpitMotionModel.CockpitNightLightingState state =
                SpitfireCockpitMotionModel.EvaluateNightLighting(
                    in _profile,
                    sunElevationDegrees,
                    _dayBounceColor,
                    _dayBounceEnergy,
                    _floodEnergyScale);

            _bounceLight.LightColor = new Color(state.BounceColor.R, state.BounceColor.G, state.BounceColor.B);
            _bounceLight.LightEnergy = state.BounceEnergy;
            _floodLight.Visible = state.FloodVisible;
            _floodLight.LightColor = new Color(state.FloodColor.R, state.FloodColor.G, state.FloodColor.B);
            _floodLight.LightEnergy = state.FloodEnergy;

            Color dialColor = new(state.DialLumeColor.R, state.DialLumeColor.G, state.DialLumeColor.B);
            for (int i = 0; i < _dialMaterials.Length; i++)
            {
                StandardMaterial3D mat = _dialMaterials[i];
                mat.EmissionEnabled = state.LumeEnabled;
                mat.Emission = dialColor;
                mat.EmissionEnergyMultiplier = state.DialLumeEnergy;
            }

            Color needleColor = new(state.NeedleLumeColor.R, state.NeedleLumeColor.G, state.NeedleLumeColor.B);
            for (int i = 0; i < _needleMaterials.Length; i++)
            {
                StandardMaterial3D mat = _needleMaterials[i];
                mat.EmissionEnabled = state.LumeEnabled;
                mat.Emission = needleColor;
                mat.EmissionEnergyMultiplier = state.NeedleLumeEnergy;
            }

            if (_horizonMaterial is not null)
            {
                _horizonMaterial.SetShaderParameter(
                    HorizonNightColorParam,
                    new Color(state.HorizonLumeColor.R, state.HorizonLumeColor.G, state.HorizonLumeColor.B));
                _horizonMaterial.SetShaderParameter(HorizonNightEnergyParam, state.HorizonLumeEnergy);
            }

            if (_reflectorMesh is not null && _reflectorMesh.Visible)
            {
                _reflectorMesh.Transparency = state.ReflectorTransparency;
            }
        }
    }

    /// <summary>
    /// Zero-allocation binder driving canopy raindrop, slipstream streak, and peripheral
    /// cold-altitude/snowstorm frost uniforms across exterior-facing glazing panes
    /// (<c>HoodPane</c>, <c>ArmourPane</c>, <c>QuarterPanes</c>). Strictly skips updates
    /// when dry so clear/midday and Gallery views incur zero shader churn.
    /// </summary>
    internal sealed class CanopyWeatherRig
    {
        private static readonly StringName ParamWeatherRain = new("weather_rain");
        private static readonly StringName ParamWeatherStretch = new("weather_stretch");
        private static readonly StringName ParamWeatherFrost = new("weather_frost");
        private static readonly StringName ParamWeatherCloudMist = new("weather_cloud_mist");
        private static readonly StringName ParamWeatherFlash = new("weather_flash");
        private static readonly StringName ParamWeatherTime = new("weather_time");
        private static readonly StringName ParamWeatherFlow = new("weather_flow");
        private static readonly StringName ParamWeatherEyeRef = new("weather_eye_ref");
        private static readonly StringName ParamWeatherLightColor = new("weather_light_color");

        private readonly ShaderMaterial[] _materials;
        private readonly bool _updatePassiveLightColor;
        private bool _wasDry = true;
        private float _flowPhase;
        private float _water = -1.0f;
        private int _lastAtmoRevision = -1;

        public CanopyWeatherRig(ShaderMaterial[] materials, Vector3 eyeRef, bool updatePassiveLightColor)
        {
            _materials = materials;
            _updatePassiveLightColor = updatePassiveLightColor;
            for (int i = 0; i < _materials.Length; i++)
            {
                _materials[i].SetShaderParameter(ParamWeatherEyeRef, eyeRef);
            }
        }

        public void Update(AircraftSimulator sim)
        {
            if (_materials.Length == 0)
            {
                return;
            }

            World.PrecipitationController.PrecipitationSnapshot precip = World.PrecipitationController.Current;
            double iasMs = Math.Sqrt(Math.Max(0.0, 2.0 * sim.Telemetry.DynamicPressurePa / Isa.SeaLevelDensityKgM3));
            CanopyWeatherFxModel.CanopyWeatherSample sample = CanopyWeatherFxModel.Compute(
                precip.RainIntensity,
                precip.SnowIntensity,
                precip.LightningFlash,
                iasMs,
                sim.State.AltitudeMeters,
                precip.ElapsedTimeSec,
                precip.CloudMistIntensity);

            // Water outlasts the rain: the air flow drives it back, or it dries at a stand.
            double dt = Engine.GetMainLoop() is SceneTree { Paused: false } tree ? tree.Root.GetProcessDeltaTime() : 0.0;
            _water = _water < 0.0f
                ? sample.RainStrength
                : CanopyWeatherFxModel.AdvanceWater(_water, dt, sample.RainStrength, iasMs);
            if (!sample.AnyActive && _water <= 0.0f)
            {
                if (_wasDry)
                {
                    return;
                }

                _wasDry = true;
                ApplyUniforms(0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, Vector2.Zero);
                return;
            }

            _flowPhase = CanopyWeatherFxModel.AdvanceFlowPhase(_flowPhase, dt, iasMs, _water);

            if (_updatePassiveLightColor)
            {
                int rev = World.SkyAtmosphereModel.CurrentRevision;
                if (_lastAtmoRevision != rev)
                {
                    _lastAtmoRevision = rev;
                    World.SkyAtmosphereState atm = World.SkyAtmosphereModel.Current;
                    float nightDim = Mathf.Lerp(1.0f, 0.24f, atm.NightFactor);
                    Color wxLight = new(
                        Mathf.Clamp((atm.SkyHorizonColor.R * 0.72f + atm.SunDiscColor.R * 0.28f) * nightDim, 0.08f, 1.15f),
                        Mathf.Clamp((atm.SkyHorizonColor.G * 0.72f + atm.SunDiscColor.G * 0.28f) * nightDim, 0.09f, 1.15f),
                        Mathf.Clamp((atm.SkyHorizonColor.B * 0.72f + atm.SunDiscColor.B * 0.28f) * nightDim, 0.12f, 1.20f));
                    for (int i = 0; i < _materials.Length; i++)
                    {
                        _materials[i].SetShaderParameter(ParamWeatherLightColor, wxLight);
                    }
                }
            }

            _wasDry = false;
            ApplyUniforms(
                _water,
                CanopyWeatherFxModel.ComputeSlipstreamStretch(iasMs),
                sample.FrostRimeStrength,
                sample.CloudMistStrength,
                sample.LightningGlint,
                _flowPhase,
                new Vector2(
                    (float)Math.Clamp(sim.Telemetry.BetaRad, -0.5, 0.5),
                    (float)Math.Clamp(sim.Telemetry.AlphaRad, -0.3, 0.5)));
        }

        private void ApplyUniforms(float rain, float stretch, float frost, float cloudMist, float flash, float time, Vector2 flow)
        {
            for (int i = 0; i < _materials.Length; i++)
            {
                ShaderMaterial mat = _materials[i];
                mat.SetShaderParameter(ParamWeatherRain, rain);
                mat.SetShaderParameter(ParamWeatherStretch, stretch);
                mat.SetShaderParameter(ParamWeatherFrost, frost);
                mat.SetShaderParameter(ParamWeatherCloudMist, cloudMist);
                mat.SetShaderParameter(ParamWeatherFlash, flash);
                mat.SetShaderParameter(ParamWeatherTime, time);
                mat.SetShaderParameter(ParamWeatherFlow, flow);
            }
        }
    }

    private readonly record struct NightLightingTargets(
        StandardMaterial3D[] DialMaterials,
        StandardMaterial3D[] NeedleMaterials,
        ShaderMaterial? HorizonMaterial,
        MeshInstance3D? ReflectorMesh);

    private static bool IsIndicatorLampNode(string name) =>
        name is "GearLampUp" or "GearLampDown"
            or "GearUp" or "GearDownLeft" or "GearDownRight"
            or "FlapRetracted" or "FlapTakeoff" or "FlapLanding";

    private static NightLightingTargets CollectNightLightingTargets(
        Node3D root,
        MeshInstance3D hood,
        MeshInstance3D armour,
        MeshInstance3D reflector,
        MeshInstance3D? mirrorPane)
    {
        var dialCopies = new Dictionary<StandardMaterial3D, StandardMaterial3D>();
        var needleCopies = new Dictionary<StandardMaterial3D, StandardMaterial3D>();
        ShaderMaterial? horizonMat = null;

        foreach (Node node in root.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is not MeshInstance3D mesh
                || mesh == hood
                || mesh == armour
                || mesh == reflector
                || mesh == mirrorPane
                || mesh.CastShadow == GeometryInstance3D.ShadowCastingSetting.ShadowsOnly)
            {
                continue;
            }

            string nodeName = mesh.Name.ToString();
            if (nodeName == "HorizonBall")
            {
                horizonMat = mesh.MaterialOverride as ShaderMaterial;
                continue;
            }

            if (IsIndicatorLampNode(nodeName) || mesh.MaterialOverride is not null || mesh.Mesh is null)
            {
                continue;
            }

            bool isPointerNode = nodeName.StartsWith("Needle", StringComparison.Ordinal)
                || nodeName == "SlipBall";
            int surfaceCount = mesh.Mesh.GetSurfaceCount();
            for (int i = 0; i < surfaceCount; i++)
            {
                if (mesh.GetSurfaceOverrideMaterial(i) is not null)
                {
                    continue;
                }
                if (mesh.Mesh.SurfaceGetMaterial(i) is not StandardMaterial3D sourceMat)
                {
                    continue;
                }

                string matName = sourceMat.ResourceName ?? string.Empty;
                if (matName.Contains("DialAtlas", StringComparison.OrdinalIgnoreCase)
                    && sourceMat.AlbedoTexture is not null)
                {
                    if (!dialCopies.TryGetValue(sourceMat, out StandardMaterial3D? copy))
                    {
                        copy = (StandardMaterial3D)sourceMat.Duplicate();
                        copy.EmissionTexture = copy.AlbedoTexture;
                        copy.EmissionOperator = BaseMaterial3D.EmissionOperatorEnum.Multiply;
                        copy.EmissionEnabled = false;
                        copy.EmissionEnergyMultiplier = 0.0f;
                        dialCopies[sourceMat] = copy;
                    }
                    mesh.SetSurfaceOverrideMaterial(i, copy);
                }
                else if (isPointerNode
                    || matName.Contains("Needle", StringComparison.OrdinalIgnoreCase)
                    || matName.Contains("SlipBall", StringComparison.OrdinalIgnoreCase)
                    || matName.Equals("CockpitBall", StringComparison.OrdinalIgnoreCase))
                {
                    if (!needleCopies.TryGetValue(sourceMat, out StandardMaterial3D? copy))
                    {
                        copy = (StandardMaterial3D)sourceMat.Duplicate();
                        copy.EmissionEnabled = false;
                        copy.EmissionEnergyMultiplier = 0.0f;
                        needleCopies[sourceMat] = copy;
                    }
                    mesh.SetSurfaceOverrideMaterial(i, copy);
                }
            }
        }

        var dials = new StandardMaterial3D[dialCopies.Count];
        int idx = 0;
        foreach (StandardMaterial3D mat in dialCopies.Values)
        {
            dials[idx++] = mat;
        }

        var needles = new StandardMaterial3D[needleCopies.Count];
        idx = 0;
        foreach (StandardMaterial3D mat in needleCopies.Values)
        {
            needles[idx++] = mat;
        }

        return new NightLightingTargets(dials, needles, horizonMat, reflector.Visible ? reflector : null);
    }

    /// <summary>Spitfire-only canopy-opening diffuse sky bounce coupled to scene solar
    /// elevation so both midday and dawn read with true interior depth without emissive cheats
    /// or black crush, plus historically authentic RAF red flood + radium lume from +5 deg down.</summary>
    private static CockpitLightingRig AddSpitfireSkyBounce(
        Node3D root, MeshInstance3D hood, MeshInstance3D armour, MeshInstance3D reflector,
        MeshInstance3D? mirrorPane = null)
    {
        foreach (Node node in root.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is MeshInstance3D mesh && mesh != hood && mesh != armour && mesh != reflector && mesh != mirrorPane)
            {
                mesh.Layers |= CockpitBounceLayer;
            }
        }

        World.SkyAtmosphereState atm = World.SkyAtmosphereModel.Current;
        float lowSun = atm.LowSunFactor;
        // Blend neutral-daylight interior bounce with soft twilight sky bounce at dawn.
        Color middayTint = new("#d8dcd6");
        Color dawnTint = new(
            Mathf.Lerp(atm.SkyAntiSolarHorizonColor.R, atm.SkyHorizonColor.R, 0.52f) * 1.15f,
            Mathf.Lerp(atm.SkyAntiSolarHorizonColor.G, atm.SkyHorizonColor.G, 0.48f) * 1.12f,
            Mathf.Lerp(atm.SkyAntiSolarHorizonColor.B, atm.SkyHorizonColor.B, 0.35f) * 1.18f);
        Color skyTint = middayTint.Lerp(dawnTint, lowSun);
        float dayEnergy = Mathf.Lerp(0.18f, 0.36f, lowSun);

        (float eyeX, float eyeY, float eyeZ) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum("spitfire-mk9");
        SpitfireCockpitMotionModel.CockpitLightPlacement placement =
            SpitfireCockpitMotionModel.ComputeLightPlacement("spitfire-mk9", eyeX, eyeY, eyeZ);
        SpitfireCockpitMotionModel.CockpitNightLightingProfile profile =
            SpitfireCockpitMotionModel.GetNightLightingProfile("spitfire-mk9");

        // Positioned at chest/coaming bounce height so indirect daylight reads the vertical
        // instrument panel without blasting the underside of the overhead windscreen frame.
        var bounce = new OmniLight3D
        {
            Position = new Vector3(placement.BounceX, placement.BounceY, placement.BounceZ),
            LightColor = skyTint,
            LightEnergy = dayEnergy,
            LightSpecular = 0.24f,
            LightCullMask = CockpitBounceLayer,
            OmniRange = placement.BounceRange,
            OmniAttenuation = 1.30f,
        };
        root.AddChild(bounce);

        SpotLight3D flood = CreateFloodSpotLight(placement, profile, specular: 0.14f);
        root.AddChild(flood);

        NightLightingTargets targets = CollectNightLightingTargets(root, hood, armour, reflector, mirrorPane);
        return new CockpitLightingRig(
            bounce, flood, skyTint, dayEnergy, profile, placement.FloodEnergyScale,
            targets.DialMaterials, targets.NeedleMaterials, targets.HorizonMaterial, targets.ReflectorMesh);
    }

    private static SpotLight3D CreateFloodSpotLight(
        SpitfireCockpitMotionModel.CockpitLightPlacement placement,
        SpitfireCockpitMotionModel.CockpitNightLightingProfile profile,
        float specular,
        Vector3? positionOverride = null)
    {
        Vector3 origin = positionOverride ?? new Vector3(placement.FloodX, placement.FloodY, placement.FloodZ);
        Vector3 aimDelta = new(
            placement.FloodTargetX - placement.FloodX,
            placement.FloodTargetY - placement.FloodY,
            placement.FloodTargetZ - placement.FloodZ);
        Vector3 forward = aimDelta.LengthSquared() > 1e-6f
            ? aimDelta.Normalized()
            : new Vector3(0.0f, -0.58f, -0.81f).Normalized();
        // Guard against collinear up-vector when Flood -> Target is nearly vertical.
        Vector3 up = MathF.Abs(forward.Dot(Vector3.Up)) > 0.98f ? Vector3.Back : Vector3.Up;
        return new SpotLight3D
        {
            Transform = new Transform3D(Basis.LookingAt(forward, up), origin),
            LightColor = new Color(profile.FloodColor.R, profile.FloodColor.G, profile.FloodColor.B),
            LightEnergy = 0.0f,
            LightSpecular = specular,
            LightCullMask = CockpitBounceLayer,
            SpotRange = placement.FloodRange,
            SpotAttenuation = placement.FloodAttenuation,
            SpotAngle = placement.FloodSpotAngleDeg,
            SpotAngleAttenuation = placement.FloodSpotAttenuation,
            ShadowEnabled = false,
            Visible = false,
        };
    }

    internal static CockpitLightingRig AddSkyBounce(
        Node3D root, MeshInstance3D hood, MeshInstance3D armour, MeshInstance3D reflector,
        Vector3? floodPosition = null, string? aircraftId = null,
        Vector3? eyePosition = null, MeshInstance3D? mirrorPane = null)
    {
        foreach (Node node in root.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is MeshInstance3D mesh && mesh != hood && mesh != armour && mesh != reflector && mesh != mirrorPane)
            {
                mesh.Layers |= CockpitBounceLayer;
            }
        }

        (float defaultEyeX, float defaultEyeY, float defaultEyeZ) =
            SpitfireCockpitMotionModel.GetHeroPilotEyeDatum(aircraftId);
        Vector3 eye = eyePosition ?? new Vector3(defaultEyeX, defaultEyeY, defaultEyeZ);
        SpitfireCockpitMotionModel.CockpitLightPlacement placement =
            SpitfireCockpitMotionModel.ComputeLightPlacement(aircraftId, eye.X, eye.Y, eye.Z);
        SpitfireCockpitMotionModel.CockpitNightLightingProfile profile =
            SpitfireCockpitMotionModel.GetNightLightingProfile(aircraftId);

        // Approximate diffuse daylight entering through the rear of the hood, anchored to the
        // actual flight-deck eye datum on multi-engine / bomber / jet cabins while staying
        // invariant on single-seat fighters.
        Color dayColor = new("#dde8fd");
        const float dayEnergy = 0.20f;
        var bounce = new OmniLight3D
        {
            Position = new Vector3(placement.BounceX, placement.BounceY, placement.BounceZ),
            LightColor = dayColor,
            LightEnergy = dayEnergy,
            LightSpecular = 0.0f,
            LightCullMask = CockpitBounceLayer,
            OmniRange = placement.BounceRange,
        };
        root.AddChild(bounce);

        SpotLight3D flood = CreateFloodSpotLight(placement, profile, specular: 0.12f, positionOverride: floodPosition);
        root.AddChild(flood);

        NightLightingTargets targets = CollectNightLightingTargets(root, hood, armour, reflector, mirrorPane);
        return new CockpitLightingRig(
            bounce, flood, dayColor, dayEnergy, profile, placement.FloodEnergyScale,
            targets.DialMaterials, targets.NeedleMaterials, targets.HorizonMaterial, targets.ReflectorMesh);
    }

    /// <summary>Showcase-only optical Perspex &amp; Mk II combiner glass for Spitfire LF Mk IX.
    /// Leaves shared <see cref="SetGlass"/> untouched for all other aircraft.</summary>
    private static ShaderMaterial SetSpitfireShowcaseGlass(
        MeshInstance3D mesh,
        float baseOpacity,
        float fresnelGain,
        float envRefl,
        float roughness,
        float edgeStrength,
        float grimeStrength,
        bool reflector,
        int priority,
        Texture2D? localRefl,
        float localReflStrength)
    {
        var material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/spitfire_canopy_glass.gdshader"),
            RenderPriority = priority,
            ResourceName = reflector ? "spitfire_reflector_glass" : "spitfire_interior_glass",
        };
        material.SetShaderParameter("base_opacity", baseOpacity);
        material.SetShaderParameter("fresnel_gain", fresnelGain);
        material.SetShaderParameter("env_refl_strength", envRefl);
        material.SetShaderParameter("glass_roughness", roughness);
        material.SetShaderParameter("edge_strength", edgeStrength);
        material.SetShaderParameter("grime_strength", grimeStrength);
        material.SetShaderParameter("reflector", reflector);
        material.SetShaderParameter("exterior_mode", false);
        World.SkyAtmosphereApplier.ApplyToCanopyMaterial(material);
        if (localRefl is not null && localReflStrength > 0.0f)
        {
            material.SetShaderParameter("local_refl_tex", localRefl);
            material.SetShaderParameter("local_refl_strength", localReflStrength);
        }
        mesh.MaterialOverride = material;
        mesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        return material;
    }

    internal static void SetGlass(MeshInstance3D mesh, float opacity, bool reflector, int priority,
        bool gyroPattern = false)
    {
        var material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/cockpit_glass.gdshader"),
            RenderPriority = priority,
        };
        material.SetShaderParameter("opacity", opacity);
        material.SetShaderParameter("reflector", reflector);
        material.SetShaderParameter("gyro_pattern", gyroPattern);
        World.SkyAtmosphereApplier.ApplyToCanopyMaterial(material);
        mesh.MaterialOverride = material;
        mesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
    }

    /// <summary>Showcase-only physically-based cockpit finishes for Spitfire LF Mk IX.
    /// Leaves shared <see cref="SetFinishes"/> intact for all other aircraft.</summary>
    private static void SetSpitfireShowcaseFinishes(MeshInstance3D structure)
    {
        Shader shader = GD.Load<Shader>("res://assets/shaders/spitfire_cockpit_finish.gdshader");
        for (int i = 0; i < structure.Mesh.GetSurfaceCount(); i++)
        {
            var finish = structure.Mesh.SurfaceGetMaterial(i)?.ResourceName.ToString() switch
            {
                // (paint, wear, roughness, metalness, wrinkle, grainScale, wearAmount, grimeStrength, weave, brushed)
                // Satin charcoal-black stove enamel panel (readable bevels/depth at noon & dawn)
                "CockpitCrackle" => (new Color("#2d302e"), new Color("#9ca098"), 0.56f, 0.08f, 0.44f, 640.0f, 0.22f, 0.30f, 0.0f, 0.0f),
                "CockpitBlind" => (new Color("#232624"), new Color("#90948c"), 0.62f, 0.06f, 0.48f, 680.0f, 0.20f, 0.26f, 0.0f, 0.0f),
                // Authentic RAF Interior Grey-Green (BS381C No. 283) — dull, greyed sage-green
                // calibrated against outdoor daylight captures (FOF Mk XVI & Prague-Kbely Mk IX)
                // so midday blue sky IBL lands in true sage-grey (H ~ 95-108 deg, R > B, S ~ 13-17%)
                // instead of pastel mint.
                "CockpitPaint" => (new Color("#6d715c"), new Color("#b8bcb4"), 0.54f, 0.12f, 0.16f, 420.0f, 0.36f, 0.48f, 0.0f, 0.0f),
                "CockpitFrame" => (new Color("#626754"), new Color("#c6cac2"), 0.36f, 0.26f, 0.10f, 440.0f, 0.58f, 0.44f, 0.0f, 0.0f),
                "CockpitFrameFlange" => (new Color("#43483b"), new Color("#bcc0b8"), 0.34f, 0.30f, 0.10f, 460.0f, 0.56f, 0.54f, 0.0f, 0.0f),
                "CockpitBakelite" => (new Color("#282420"), new Color("#584c40"), 0.36f, 0.02f, 0.14f, 520.0f, 0.22f, 0.38f, 0.0f, 0.0f),
                // Wartime dark walnut-brown phenolic Bakelite (2.25-in small-case gauges & levers;
                // calibrated against FOF Mk XVI & Kbely Mk IX — muted dark brown, never bright red).
                "CockpitBakeliteBrown" => (new Color("#462c1e"), new Color("#6e503d"), 0.38f, 0.03f, 0.12f, 520.0f, 0.18f, 0.34f, 0.0f, 0.0f),
                "CockpitAlloy" => (new Color("#a4aaa2"), new Color("#d4d8d2"), 0.36f, 0.78f, 0.08f, 440.0f, 0.52f, 0.44f, 0.0f, 0.82f),
                "CockpitResin" => (new Color("#623422"), new Color("#926a50"), 0.44f, 0.03f, 0.22f, 380.0f, 0.24f, 0.38f, 0.0f, 0.0f),
                "CockpitLeather" => (new Color("#2d221a"), new Color("#564334"), 0.60f, 0.00f, 0.38f, 540.0f, 0.24f, 0.36f, 0.0f, 0.0f),
                "CockpitWebbing" => (new Color("#988660"), new Color("#c8b68c"), 0.84f, 0.00f, 0.22f, 480.0f, 0.10f, 0.32f, 0.65f, 0.0f),
                "CockpitSteel" => (new Color("#727670"), new Color("#c2c6c0"), 0.42f, 0.74f, 0.10f, 460.0f, 0.62f, 0.66f, 0.0f, 0.80f),
                "CockpitFasteners" => (new Color("#787c74"), new Color("#c8ccc4"), 0.44f, 0.66f, 0.12f, 480.0f, 0.68f, 0.68f, 0.0f, 0.85f),
                "CockpitBrass" => (new Color("#966c38"), new Color("#d6ac66"), 0.38f, 0.78f, 0.08f, 420.0f, 0.40f, 0.52f, 0.0f, 0.55f),
                "CockpitRubber" => (new Color("#292a27"), new Color("#4c4a42"), 0.82f, 0.00f, 0.32f, 620.0f, 0.18f, 0.58f, 0.0f, 0.0f),
                "CockpitRed" => (new Color("#962618"), new Color("#c4785e"), 0.36f, 0.04f, 0.14f, 480.0f, 0.24f, 0.38f, 0.0f, 0.0f),
                _ => default,
            };
            if (finish.Item3 == 0.0f)
            {
                continue;
            }
            var material = new ShaderMaterial { Shader = shader };
            material.SetShaderParameter("paint", finish.Item1);
            material.SetShaderParameter("wear", finish.Item2);
            material.SetShaderParameter("roughness", finish.Item3);
            material.SetShaderParameter("metalness", finish.Item4);
            material.SetShaderParameter("wrinkle", finish.Item5);
            material.SetShaderParameter("grain_scale", finish.Item6);
            material.SetShaderParameter("wear_amount", finish.Item7);
            material.SetShaderParameter("grime_strength", finish.Item8);
            material.SetShaderParameter("weave", finish.Item9);
            material.SetShaderParameter("brushed", finish.Item10);
            structure.SetSurfaceOverrideMaterial(i, material);
        }
    }

    private readonly record struct FleetFinishPreset(
        Color Paint,
        Color Wear,
        float Roughness,
        float Metalness,
        float Wrinkle,
        float GrainScale,
        float WearAmount,
        float GrimeStrength,
        float Weave,
        float Brushed);

    internal static void SetFinishes(MeshInstance3D structure, bool microNormal = true)
    {
        Shader shader = GD.Load<Shader>("res://assets/shaders/cockpit_finish.gdshader");
        for (int i = 0; i < structure.Mesh.GetSurfaceCount(); i++)
        {
            Material? rawMat = structure.Mesh.SurfaceGetMaterial(i);
            if (rawMat is StandardMaterial3D stdMat
                && (stdMat.AlbedoTexture is not null
                    || stdMat.Transparency != BaseMaterial3D.TransparencyEnum.Disabled))
            {
                // Preserve authored PBR textured surfaces (crinkle/paint/tub/dial maps)
                // and transparent glazing/edge/fluid surfaces untouched.
                continue;
            }

            string matName = rawMat?.ResourceName ?? string.Empty;
            Color? sourceColor = rawMat is StandardMaterial3D s ? s.AlbedoColor : null;
            if (!TryResolveFleetFinish(matName, sourceColor, out FleetFinishPreset finish))
            {
                continue;
            }

            var material = new ShaderMaterial { Shader = shader };
            material.SetShaderParameter("paint", finish.Paint);
            material.SetShaderParameter("wear", finish.Wear);
            material.SetShaderParameter("roughness", finish.Roughness);
            material.SetShaderParameter("metalness", finish.Metalness);
            material.SetShaderParameter("wrinkle", finish.Wrinkle);
            material.SetShaderParameter("micro_normal", microNormal);
            material.SetShaderParameter("grain_scale", finish.GrainScale);
            material.SetShaderParameter("wear_amount", finish.WearAmount);
            material.SetShaderParameter("grime_strength", finish.GrimeStrength);
            material.SetShaderParameter("weave", finish.Weave);
            material.SetShaderParameter("brushed", finish.Brushed);
            structure.SetSurfaceOverrideMaterial(i, material);
        }
    }

    private static bool TryResolveFleetFinish(string matName, Color? sourceColor, out FleetFinishPreset finish)
    {
        finish = matName switch
        {
            // (paint, wear, roughness, metalness, wrinkle, grainScale, wearAmount, grimeStrength, weave, brushed)
            "CockpitCrackle" => new(new("#222422"), new("#8c9088"), 0.84f, 0.06f, 0.50f, 660.0f, 0.24f, 0.32f, 0.0f, 0.0f),
            "CockpitBlind" => new(new("#1a1c1b"), new("#82867e"), 0.86f, 0.05f, 0.52f, 680.0f, 0.22f, 0.28f, 0.0f, 0.0f),
            "CockpitPaint" => new(new("#6a7352"), new("#b4b8aa"), 0.54f, 0.12f, 0.16f, 420.0f, 0.38f, 0.44f, 0.0f, 0.0f),
            "CockpitFrame" => new(new("#596246"), new("#bcc0b2"), 0.50f, 0.20f, 0.12f, 440.0f, 0.52f, 0.42f, 0.0f, 0.0f),
            "CockpitRlm66" => new(new("#4e5354"), new("#a8aca6"), 0.54f, 0.12f, 0.16f, 440.0f, 0.38f, 0.44f, 0.0f, 0.0f),
            "CockpitRlm66Frame" => new(new("#42484b"), new("#b2b6b0"), 0.50f, 0.22f, 0.12f, 460.0f, 0.54f, 0.44f, 0.0f, 0.0f),
            "CockpitBakelite" => new(new("#282420"), new("#564a3e"), 0.38f, 0.02f, 0.14f, 520.0f, 0.20f, 0.34f, 0.0f, 0.0f),
            "CockpitBakeliteBrown" => new(new("#462c1e"), new("#6e503d"), 0.40f, 0.02f, 0.12f, 520.0f, 0.18f, 0.32f, 0.0f, 0.0f),
            "CockpitResin" => new(new("#5e3622"), new("#926a50"), 0.48f, 0.03f, 0.22f, 400.0f, 0.24f, 0.38f, 0.0f, 0.0f),
            "CockpitWebbing" => new(new("#94825e"), new("#c4b28a"), 0.86f, 0.00f, 0.22f, 480.0f, 0.10f, 0.32f, 0.65f, 0.0f),
            "CockpitSteel" => new(new("#6e726d"), new("#bcc0ba"), 0.40f, 0.76f, 0.10f, 460.0f, 0.56f, 0.54f, 0.0f, 0.78f),
            "CockpitFasteners" => new(new("#7a7e76"), new("#c6cac2"), 0.42f, 0.68f, 0.12f, 480.0f, 0.60f, 0.56f, 0.0f, 0.82f),
            "CockpitBrass" => new(new("#946b38"), new("#d0a864"), 0.38f, 0.78f, 0.08f, 420.0f, 0.42f, 0.48f, 0.0f, 0.58f),
            "CockpitCopper" => new(new("#8e4f34"), new("#c88864"), 0.40f, 0.76f, 0.08f, 420.0f, 0.38f, 0.48f, 0.0f, 0.54f),
            "CockpitAlloy" => new(new("#9ea49e"), new("#cfd4ce"), 0.36f, 0.78f, 0.08f, 440.0f, 0.48f, 0.42f, 0.0f, 0.80f),
            "CockpitLeather" => new(new("#342419"), new("#5c4635"), 0.82f, 0.00f, 0.40f, 540.0f, 0.24f, 0.38f, 0.0f, 0.0f),
            "CockpitRubber" => new(new("#242624"), new("#484a45"), 0.86f, 0.00f, 0.36f, 620.0f, 0.16f, 0.50f, 0.0f, 0.0f),
            "CockpitBrownPrimer" => new(new("#5c3526"), new("#9a705a"), 0.58f, 0.16f, 0.18f, 440.0f, 0.34f, 0.46f, 0.0f, 0.0f),
            // Calibrated muted wartime painted/anodized control knobs (replacing overly vivid plastic hues)
            "CockpitRed" => new(new("#82241a"), new("#b46e56"), 0.44f, 0.06f, 0.14f, 480.0f, 0.28f, 0.38f, 0.0f, 0.0f),
            "CockpitYellow" => new(new("#9c7422"), new("#c8a65a"), 0.48f, 0.05f, 0.14f, 480.0f, 0.26f, 0.38f, 0.0f, 0.0f),
            "CockpitBlue" => new(new("#2d4d5e"), new("#74909e"), 0.50f, 0.10f, 0.14f, 460.0f, 0.30f, 0.40f, 0.0f, 0.0f),
            _ => default,
        };
        if (finish.Roughness > 0.0f)
        {
            return true;
        }

        if (string.IsNullOrEmpty(matName)
            || matName.EndsWith("Lamp", StringComparison.Ordinal)
            || matName.EndsWith("Mirror", StringComparison.Ordinal)
            || matName.EndsWith("Needle", StringComparison.Ordinal)
            || matName.EndsWith("SlipBall", StringComparison.Ordinal)
            || matName.EndsWith("Ball", StringComparison.Ordinal)
            || matName.EndsWith("Optic", StringComparison.Ordinal)
            || matName.EndsWith("Glass", StringComparison.Ordinal)
            || matName.EndsWith("Edge", StringComparison.Ordinal)
            || matName.EndsWith("Fluid", StringComparison.Ordinal)
            || matName.EndsWith("Dark", StringComparison.Ordinal)
            || matName.EndsWith("Green", StringComparison.Ordinal)
            || matName.EndsWith("MapSheet", StringComparison.Ordinal))
        {
            return false;
        }

        if (matName.EndsWith("Steel", StringComparison.Ordinal))
        {
            finish = new(new("#6e726d"), new("#bcc0ba"), 0.40f, 0.76f, 0.10f, 460.0f, 0.56f, 0.54f, 0.0f, 0.78f);
            return true;
        }
        if (matName.EndsWith("Fasteners", StringComparison.Ordinal))
        {
            finish = new(new("#7a7e76"), new("#c6cac2"), 0.42f, 0.68f, 0.12f, 480.0f, 0.60f, 0.56f, 0.0f, 0.82f);
            return true;
        }
        if (matName.EndsWith("Brass", StringComparison.Ordinal))
        {
            finish = new(new("#946b38"), new("#d0a864"), 0.38f, 0.78f, 0.08f, 420.0f, 0.42f, 0.48f, 0.0f, 0.58f);
            return true;
        }
        if (matName.EndsWith("Copper", StringComparison.Ordinal))
        {
            finish = new(new("#8e4f34"), new("#c88864"), 0.40f, 0.76f, 0.08f, 420.0f, 0.38f, 0.48f, 0.0f, 0.54f);
            return true;
        }
        if (matName.EndsWith("Alloy", StringComparison.Ordinal))
        {
            finish = new(new("#9ea49e"), new("#cfd4ce"), 0.36f, 0.78f, 0.08f, 440.0f, 0.48f, 0.42f, 0.0f, 0.80f);
            return true;
        }
        if (matName.EndsWith("Leather", StringComparison.Ordinal))
        {
            finish = new(new("#342419"), new("#5c4635"), 0.82f, 0.00f, 0.40f, 540.0f, 0.24f, 0.38f, 0.0f, 0.0f);
            return true;
        }
        if (matName.EndsWith("Rubber", StringComparison.Ordinal))
        {
            finish = new(new("#242624"), new("#484a45"), 0.86f, 0.00f, 0.36f, 620.0f, 0.16f, 0.50f, 0.0f, 0.0f);
            return true;
        }
        if (matName.EndsWith("BakeliteBrown", StringComparison.Ordinal))
        {
            finish = new(new("#462c1e"), new("#6e503d"), 0.40f, 0.02f, 0.12f, 520.0f, 0.18f, 0.32f, 0.0f, 0.0f);
            return true;
        }
        if (matName.EndsWith("Bakelite", StringComparison.Ordinal))
        {
            finish = new(new("#282420"), new("#564a3e"), 0.38f, 0.02f, 0.14f, 520.0f, 0.20f, 0.34f, 0.0f, 0.0f);
            return true;
        }
        if (matName.EndsWith("Webbing", StringComparison.Ordinal))
        {
            finish = new(new("#94825e"), new("#c4b28a"), 0.86f, 0.00f, 0.22f, 480.0f, 0.10f, 0.32f, 0.65f, 0.0f);
            return true;
        }
        if (matName.EndsWith("BrownPrimer", StringComparison.Ordinal)
            || matName.EndsWith("OxidePrimer", StringComparison.Ordinal)
            || matName.EndsWith("SeatResin", StringComparison.Ordinal))
        {
            finish = new(new("#5c3526"), new("#9a705a"), 0.58f, 0.16f, 0.18f, 440.0f, 0.34f, 0.46f, 0.0f, 0.0f);
            return true;
        }
        if (matName.EndsWith("Red", StringComparison.Ordinal))
        {
            finish = new(new("#82241a"), new("#b46e56"), 0.44f, 0.06f, 0.14f, 480.0f, 0.28f, 0.38f, 0.0f, 0.0f);
            return true;
        }
        if (matName.EndsWith("Yellow", StringComparison.Ordinal)
            || matName.EndsWith("Amber", StringComparison.Ordinal))
        {
            finish = new(new("#9c7422"), new("#c8a65a"), 0.48f, 0.05f, 0.14f, 480.0f, 0.26f, 0.38f, 0.0f, 0.0f);
            return true;
        }
        if (matName.EndsWith("Blue", StringComparison.Ordinal)
            || matName.EndsWith("OxygenSlate", StringComparison.Ordinal))
        {
            finish = new(new("#2d4d5e"), new("#74909e"), 0.50f, 0.10f, 0.14f, 460.0f, 0.30f, 0.40f, 0.0f, 0.0f);
            return true;
        }
        if ((matName.EndsWith("Flange", StringComparison.Ordinal)
                || matName.EndsWith("ZincChromate", StringComparison.Ordinal))
            && sourceColor is Color authored)
        {
            finish = new(authored, new("#b4b8b0"), 0.52f, 0.22f, 0.14f, 460.0f, 0.48f, 0.46f, 0.0f, 0.0f);
            return true;
        }

        return false;
    }

    public void SyncAtmosphere()
    {
        _lightingRig.Update(World.SkyAtmosphereModel.Current.SunElevationDegrees);
        int atmoRev = World.SkyAtmosphereModel.CurrentRevision;
        if (_lastCanopyAtmosphereRevision != atmoRev)
        {
            _lastCanopyAtmosphereRevision = atmoRev;
            for (int i = 0; i < _canopyGlassMaterials.Length; i++)
            {
                World.SkyAtmosphereApplier.ApplyToCanopyMaterial(_canopyGlassMaterials[i]);
            }
        }
        if (_mirrorViewport is not null && _mirrorCamera is not null && _cockpitActive && Root.Visible
            && !MirrorDisabledForDiagnostics)
        {
            _mirrorCamera.GlobalTransform = Root.GlobalTransform * MirrorCameraLocalTransform;
            _mirrorViewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Once;
            World.PacingTrace.CountSubViewportRender();
        }
    }

    public void UpdateShowcaseIndicators(
        double elevator, double aileron, double rudder,
        double throttle, double rpm, double flapPosition, double gearPosition)
    {
        SpitfireCockpitMotionModel.StickAngles stick =
            SpitfireCockpitMotionModel.ComputeStickAnglesDeg(elevator, aileron);
        if (_controlColumn is not null)
        {
            _controlColumn.RotationDegrees = new Vector3(stick.ColumnPitchDeg, 0.0f, 0.0f);
        }
        if (_spadeGrip is not null)
        {
            _spadeGrip.RotationDegrees = new Vector3(0.0f, 0.0f, stick.SpadeRollDeg);
        }
        SpitfireCockpitMotionModel.RudderPedalOffsets pedals =
            SpitfireCockpitMotionModel.ComputeRudderPedalOffsetsM(rudder);
        if (_pedalLeft is not null)
        {
            _pedalLeft.Position = _pedalLeftRest + new Vector3(0.0f, 0.0f, pedals.LeftDeltaZ);
        }
        if (_pedalRight is not null)
        {
            _pedalRight.Position = _pedalRightRest + new Vector3(0.0f, 0.0f, pedals.RightDeltaZ);
        }
        SpitfireCockpitMotionModel.EngineLeverAngles levers =
            SpitfireCockpitMotionModel.ComputeEngineLeversDeg(throttle, rpm, 600.0, 3000.0, 1.0);
        if (_throttleLever is not null)
        {
            _throttleLever.RotationDegrees = new Vector3(levers.ThrottlePitchDeg, 0.0f, 0.0f);
        }
        if (_propLever is not null)
        {
            _propLever.RotationDegrees = new Vector3(levers.PropPitchDeg, 0.0f, 0.0f);
        }
        SpitfireCockpitMotionModel.UndercarriageState gear =
            SpitfireCockpitMotionModel.ComputeUndercarriageState(gearPosition);
        if (_chassisSelector is not null)
        {
            _chassisSelector.RotationDegrees = new Vector3(gear.SelectorPitchDeg, 0.0f, 0.0f);
        }
        int lampStateCode = (int)gear.LampState;
        if (lampStateCode != _lastGearLampState)
        {
            _lastGearLampState = lampStateCode;
            if (_gearUpLampMat is not null)
            {
                _gearUpLampMat.EmissionEnabled = gear.UpLit;
                _gearUpLampMat.AlbedoColor = gear.UpLit
                    ? new Color(1.0f, 0.92f, 0.88f)
                    : new Color(0.14f, 0.12f, 0.12f);
            }
            if (_gearDownLampMat is not null)
            {
                _gearDownLampMat.EmissionEnabled = gear.DownLit;
                _gearDownLampMat.AlbedoColor = gear.DownLit
                    ? new Color(0.88f, 1.0f, 0.90f)
                    : new Color(0.11f, 0.13f, 0.11f);
            }
        }
        if (_flapLever is not null)
        {
            _flapLever.RotationDegrees = new Vector3(
                SpitfireCockpitMotionModel.ComputeFlapLeverDeg(flapPosition), 0.0f, 0.0f);
        }
        SetAngle("NeedleRpm", Linear(rpm, 0, 3500));
    }

    public void UpdateFrom(AircraftSimulator sim, double? trueHeadingDegrees) =>
        UpdateFrom(sim, 0.0, Controls.Neutral, trueHeadingDegrees);

    public void UpdateFrom(AircraftSimulator sim, double delta, Controls controls, double? trueHeadingDegrees)
    {
        _lightingRig.Update(World.SkyAtmosphereModel.Current.SunElevationDegrees);
        _weatherRig.Update(sim);
        int atmoRev = World.SkyAtmosphereModel.CurrentRevision;
        if (_lastCanopyAtmosphereRevision != atmoRev)
        {
            _lastCanopyAtmosphereRevision = atmoRev;
            for (int i = 0; i < _canopyGlassMaterials.Length; i++)
            {
                World.SkyAtmosphereApplier.ApplyToCanopyMaterial(_canopyGlassMaterials[i]);
            }
        }
        // Use dynamic pressure rather than true airspeed; no pitot compressibility or instrument error.
        SetAngle("NeedleAirspeed", AirspeedAngle(
            Math.Sqrt(2.0 * sim.Telemetry.DynamicPressurePa / Isa.SeaLevelDensityKgM3) * 2.23693629));

        double feet = sim.State.AltitudeMeters * FeetPerMeter;
        SetAngle("NeedleAltitude", (float)(feet % 1000 / 1000 * 360));
        SetAngle("NeedleAltitudeThousands", (float)(feet % 10000 / 10000 * 360));
        SetAngle("NeedleClimb", Linear(sim.State.VelocityEnu.Z * FeetPerMeter * 60, -3000, 3000));

        Basis basis = SimBridge.ToGodot(sim.State.Orientation);
        float heading = (float?)trueHeadingDegrees ?? Mathf.RadToDeg(Mathf.Atan2(-basis.Z.X, basis.Z.Z));
        SetAngle("DirectionCard", -heading);
        SetAngle("CompassCard", -heading);
        float pitch = Mathf.Asin(Mathf.Clamp(-basis.Z.Y, -1, 1));
        float roll = Mathf.Atan2(-basis.X.Y, basis.Y.Y);
        _horizon.SetShaderParameter(HorizonPitchParam, Mathf.Clamp(pitch * 1.35f, -0.8f, 0.8f));
        _horizon.SetShaderParameter(HorizonRollParam, roll);
        SetAngle("NeedleTurn", Linear(sim.State.AngularVelocityBody.Z, -0.10472, 0.10472, -45, 45));

        // Sideslip angle is only a proxy for a ball's lateral specific force.
        float slip = (float)Math.Clamp(sim.Telemetry.BetaRad / 0.14, -1.0, 1.0);
        _moving["SlipBall"].Position = _slipCenter + new Vector3(slip * 0.023f, slip * slip * 0.005f, 0);

        SetAngle("NeedleRpm", Linear(sim.EngineRpm, 0, 3500));
        double boost = (sim.ManifoldPressureInHg - 29.92126) * 0.491154;
        SetAngle("NeedleBoost", Linear(boost, -4, 20));
        SetAngle("NeedleCoolant", Linear(sim.CoolantC, 0, 150));
        SetAngle("NeedleOilTemp", Linear(sim.OilC, 0, 120));

        // The sim has one fuel store. Display the lower 37 gal of the nominal
        // 85-gal installation, assuming gravity feed from the upper tank.
        double fraction = sim.State.FuelKg / sim.Definition.FuelMassKg;
        SetAngle("NeedleFuel", Linear(Math.Clamp(85 * fraction, 0, 37), 0, 40));

        // Live control column (floor-pivot pitch) and column-top hinged spade grip (roll).
        SpitfireCockpitMotionModel.StickAngles stick =
            SpitfireCockpitMotionModel.ComputeStickAnglesDeg(controls.Elevator, controls.Aileron);
        if (_controlColumn is not null)
        {
            _controlColumn.RotationDegrees = new Vector3(stick.ColumnPitchDeg, 0.0f, 0.0f);
        }
        if (_spadeGrip is not null)
        {
            _spadeGrip.RotationDegrees = new Vector3(0.0f, 0.0f, stick.SpadeRollDeg);
        }

        // Parallel-link rudder pedals.
        SpitfireCockpitMotionModel.RudderPedalOffsets pedals =
            SpitfireCockpitMotionModel.ComputeRudderPedalOffsetsM(controls.Rudder);
        if (_pedalLeft is not null)
        {
            _pedalLeft.Position = _pedalLeftRest + new Vector3(0.0f, 0.0f, pedals.LeftDeltaZ);
        }
        if (_pedalRight is not null)
        {
            _pedalRight.Position = _pedalRightRest + new Vector3(0.0f, 0.0f, pedals.RightDeltaZ);
        }

        // Port quadrant levers (throttle, governed airscrew RPM, idle cut-off / mixture).
        SpitfireCockpitMotionModel.EngineLeverAngles levers =
            SpitfireCockpitMotionModel.ComputeEngineLeversDeg(
                controls.Throttle, sim.EngineRpm,
                sim.Definition.IdleRpm, sim.Definition.MaxRpm,
                controls.Mixture);
        if (_throttleLever is not null)
        {
            _throttleLever.RotationDegrees = new Vector3(levers.ThrottlePitchDeg, 0.0f, 0.0f);
        }
        if (_propLever is not null)
        {
            _propLever.RotationDegrees = new Vector3(levers.PropPitchDeg, 0.0f, 0.0f);
        }
        if (_mixtureLever is not null)
        {
            _mixtureLever.RotationDegrees = new Vector3(levers.MixturePitchDeg, 0.0f, 0.0f);
        }

        // Port trim wheels (#30 elevator, #27 rudder bias) and panel elevator trim indicator (#24).
        SpitfireCockpitMotionModel.TrimAngles trim =
            SpitfireCockpitMotionModel.ComputeTrimAnglesDeg(controls.TrimElevator, controls.TrimRudder);
        if (_elevatorTrimWheel is not null)
        {
            _elevatorTrimWheel.RotationDegrees = new Vector3(trim.ElevatorWheelDeg, 0.0f, 0.0f);
        }
        if (_rudderTrimWheel is not null)
        {
            _rudderTrimWheel.RotationDegrees = new Vector3(trim.RudderWheelDeg, 0.0f, 0.0f);
        }
        if (_needleElevTrim is not null)
        {
            _needleElevTrim.RotationDegrees = new Vector3(0.0f, 0.0f, trim.ElevatorIndicatorDeg);
        }

        // Undercarriage indicator (#2 UP/DOWN windows) and starboard rotary chassis selector (#52).
        SpitfireCockpitMotionModel.UndercarriageState gear =
            SpitfireCockpitMotionModel.ComputeUndercarriageState(sim.GearPosition);
        if (_chassisSelector is not null)
        {
            _chassisSelector.RotationDegrees = new Vector3(gear.SelectorPitchDeg, 0.0f, 0.0f);
        }
        int lampStateCode = (int)gear.LampState;
        if (lampStateCode != _lastGearLampState)
        {
            _lastGearLampState = lampStateCode;
            if (_gearUpLampMat is not null)
            {
                _gearUpLampMat.EmissionEnabled = gear.UpLit;
                _gearUpLampMat.AlbedoColor = gear.UpLit
                    ? new Color(1.0f, 0.92f, 0.88f)
                    : new Color(0.14f, 0.12f, 0.12f);
            }
            if (_gearDownLampMat is not null)
            {
                _gearDownLampMat.EmissionEnabled = gear.DownLit;
                _gearDownLampMat.AlbedoColor = gear.DownLit
                    ? new Color(0.88f, 1.0f, 0.90f)
                    : new Color(0.11f, 0.13f, 0.11f);
            }
        }

        // Panel pneumatic split-flap finger lever (#5).
        if (_flapLever is not null)
        {
            _flapLever.RotationDegrees = new Vector3(
                SpitfireCockpitMotionModel.ComputeFlapLeverDeg(sim.FlapPosition), 0.0f, 0.0f);
        }

        // The live rear-view mirror is scheduled by CockpitMirrorDriver.StepMirror at the end of
        // the idle pass, once the camera pose for this frame is final.
    }

    /// <summary>
    /// Live aft-facing rear-view mirror: re-rendered at 15 Hz while the cockpit is active and
    /// the mirror glass can be on screen, never while it is off screen (spec 0038: a hidden
    /// mirror cost a 15 Hz frame spike looking sideways), and on the first frame it comes back
    /// into view so it never shows a stale image. What each re-render draws is set by
    /// <see cref="RearViewMirrorRig"/>. Called by <see cref="CockpitMirrorDriver"/>.
    /// </summary>
    public void StepMirror(double delta)
    {
        if (_mirrorViewport is null || _mirrorCamera is null || MirrorDisabledForDiagnostics)
        {
            return;
        }

        bool visible = _cockpitActive && Root.Visible && Root.IsVisibleInTree() && IsMirrorGlassInView();
        if (!visible)
        {
            _mirrorForceImmediate = true;
        }
        _mirrorRig?.SampleTiming();
        double interval = RearViewMirrorRig.Current.Every ? 1e-5 : SpitfireCockpitMotionModel.MirrorUpdateIntervalSec;
        if (SpitfireCockpitMotionModel.ShouldUpdateMirror(
            ref _mirrorAccumulatorSec, delta,
            interval,
            visible,
            ref _mirrorForceImmediate))
        {
            _mirrorRig?.PrepareRender();
            _mirrorCamera.GlobalTransform = Root.GlobalTransform * MirrorCameraLocalTransform;
            _mirrorViewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Once;
            World.PacingTrace.CountSubViewportRender();
        }
    }

    public void ReportMirror() => _mirrorRig?.Report();

    private bool IsMirrorGlassInView()
    {
        if (Root.GetViewport()?.GetCamera3D() is not Camera3D camera || !_hasMirrorGlassCorners)
        {
            return true;
        }

        Transform3D rootToCamera = camera.GlobalTransform.AffineInverse() * Root.GlobalTransform;
        for (int i = 0; i < 8; i++)
        {
            Vector3 p = rootToCamera * _mirrorGlassCorners[i];
            _mirrorCornerScratch[3 * i] = p.X;
            _mirrorCornerScratch[3 * i + 1] = p.Y;
            _mirrorCornerScratch[3 * i + 2] = p.Z;
        }
        Projection projection = camera.GetCameraProjection();
        return SpitfireCockpitMotionModel.ArePointsInPerspectiveView(
            _mirrorCornerScratch, 1.0 / projection.X.X, 1.0 / projection.Y.Y,
            SpitfireCockpitMotionModel.MirrorFrustumMarginDeg * Math.PI / 180.0);
    }

    private void SetAngle(string name, float clockwiseDegrees) =>
        _moving[name].RotationDegrees = new Vector3(0, 0, -clockwiseDegrees);

    private static float Linear(double v, double lo, double hi, float start = -135, float end = 135) =>
        Mathf.Lerp(start, end, (float)Math.Clamp((v - lo) / (hi - lo), 0, 1));

    private static float AirspeedAngle(double mph)
    {
        for (int i = 1; i < AirspeedMarks.Length; i++)
        {
            if (mph <= AirspeedMarks[i])
            {
                return Linear(mph, AirspeedMarks[i - 1], AirspeedMarks[i], AirspeedAngles[i - 1], AirspeedAngles[i]);
            }
        }
        return AirspeedAngles[^1];
    }
}
