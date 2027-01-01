using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game;

/// <summary>Render-only sensors and material bindings for the Griffon XIVe instrument fit.</summary>
internal sealed class SpitfireMk14Cockpit : IShowcaseHeroCockpit, IMirrorHostCockpit
{
    private static readonly StringName HorizonPitchParam = "pitch";
    private static readonly StringName HorizonRollParam = "roll";
    private static readonly Transform3D MirrorCameraLocalTransform = new(
        Basis.FromEuler(new Vector3(Mathf.DegToRad(-4.0f), Mathf.Pi, 0.0f)),
        new Vector3(0.0f, 0.885f, -0.57f));
    private static readonly double[] AirspeedMarks = [40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 500];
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
    private readonly SpitfireCockpit.CockpitLightingRig _lightingRig;
    private readonly SpitfireCockpit.CanopyWeatherRig _weatherRig;
    private readonly ShaderMaterial[] _canopyGlassMaterials;
    private int _lastCanopyAtmosphereRevision;
    private readonly StandardMaterial3D? _fuelPressureLamp;
    private int _lastGearLampState = -1;
    private bool _cockpitActive = true;
    private bool _mirrorForceImmediate = true;
    private double _mirrorAccumulatorSec;
    private readonly Vector3[] _mirrorGlassCorners = new Vector3[8];
    private readonly double[] _mirrorCornerScratch = new double[24];
    private bool _hasMirrorGlassCorners;
    private RearViewMirrorRig? _mirrorRig;

    private SpitfireMk14Cockpit(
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
        SpitfireCockpit.CockpitLightingRig lightingRig,
        SpitfireCockpit.CanopyWeatherRig weatherRig,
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
        if (root.FindChild("FuelPressureWarningLamp", true, false) is MeshInstance3D fuelLamp)
        {
            _fuelPressureLamp = new StandardMaterial3D
            {
                AlbedoColor = new Color("#6b1812"),
                Roughness = 0.32f,
                EmissionEnabled = true,
                Emission = new Color("#c62f22"),
                EmissionEnergyMultiplier = 0.0f,
            };
            fuelLamp.MaterialOverride = _fuelPressureLamp;
            fuelLamp.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        }
    }

    public Node3D Root { get; }

    public static SpitfireMk14Cockpit? Load(Node3D parent, string path)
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
        Shader passiveGlass = GD.Load<Shader>("res://assets/shaders/cockpit_passive_glass.gdshader");
        // Exterior-facing canopy panes only (ReflectorPane and GaugeGlazing stay strictly dry).
        ShaderMaterial hoodMat = FighterCockpit.SetPassiveGlazing(hood, passiveGlass, 0.012f, 0, glassMode: 0);
        ShaderMaterial armourMat = FighterCockpit.SetPassiveGlazing(armour, passiveGlass, 0.024f, 1, glassMode: 1);
        var weatherGlassList = new List<ShaderMaterial>(3) { hoodMat, armourMat };
        var canopyGlassList = new List<ShaderMaterial>(5) { hoodMat, armourMat };
        SetGlass(reflector, 0.06f, true, 2);
        if (reflector.MaterialOverride is ShaderMaterial reflMat)
        {
            canopyGlassList.Add(reflMat);
        }
        if (root.FindChild("QuarterPanes", true, false) is MeshInstance3D quarter)
        {
            ShaderMaterial quarterMat = FighterCockpit.SetPassiveGlazing(quarter, passiveGlass, 0.014f, 0, glassMode: 0);
            weatherGlassList.Add(quarterMat);
            canopyGlassList.Add(quarterMat);
        }
        if (root.FindChild("GaugeGlazing", true, false) is MeshInstance3D gauges)
        {
            canopyGlassList.Add(FighterCockpit.SetPassiveGlazing(gauges, passiveGlass, 0.010f, 1, glassMode: 2));
        }
        SetFinishes(structure);
        Node3D? hoodFrame = SpitfireCockpit.BindAnimatedControl(root, "CockpitHoodFrame", applyShowcaseFinishes: false);
        Node3D? controlColumn = SpitfireCockpit.BindAnimatedControl(root, "ControlColumn", applyShowcaseFinishes: false);
        Node3D? spadeGrip = SpitfireCockpit.BindAnimatedControl(root, "SpadeGrip", applyShowcaseFinishes: false);
        Node3D? pedalLeft = SpitfireCockpit.BindAnimatedControl(root, "RudderPedalLeft", applyShowcaseFinishes: false);
        Node3D? pedalRight = SpitfireCockpit.BindAnimatedControl(root, "RudderPedalRight", applyShowcaseFinishes: false);
        Node3D? throttleLever = SpitfireCockpit.BindAnimatedControl(root, "ThrottleLever", applyShowcaseFinishes: false);
        Node3D? propLever = SpitfireCockpit.BindAnimatedControl(root, "PropLever", applyShowcaseFinishes: false);
        Node3D? mixtureLever = SpitfireCockpit.BindAnimatedControl(root, "MixtureLever", applyShowcaseFinishes: false);
        Node3D? elevatorTrimWheel = SpitfireCockpit.BindAnimatedControl(root, "ElevatorTrimWheel", applyShowcaseFinishes: false);
        Node3D? rudderTrimWheel = SpitfireCockpit.BindAnimatedControl(root, "RudderTrimWheel", applyShowcaseFinishes: false);
        Node3D? needleElevTrim = root.FindChild("NeedleElevTrim", true, false) as Node3D;
        if (needleElevTrim is GeometryInstance3D trimNeedleGeom)
        {
            trimNeedleGeom.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        }
        Node3D? chassisSelector = SpitfireCockpit.BindAnimatedControl(root, "ChassisSelector", applyShowcaseFinishes: false);
        Node3D? flapLever = SpitfireCockpit.BindAnimatedControl(root, "FlapLever", applyShowcaseFinishes: false);
        StandardMaterial3D? gearUpLampMat = SpitfireCockpit.BindGearLamp(root, "GearLampUp", new Color(1.0f, 0.28f, 0.14f), 3.4f);
        StandardMaterial3D? gearDownLampMat = SpitfireCockpit.BindGearLamp(root, "GearLampDown", new Color(0.22f, 1.0f, 0.34f), 3.0f);
        (SubViewport? mirrorViewport, Camera3D? mirrorCamera, MeshInstance3D? mirrorPane) =
            SpitfireCockpit.BindRearViewMirror(root);
        (float eyeX, float eyeY, float eyeZ) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum("spitfire-mk14");
        SpitfireCockpit.CockpitLightingRig lightingRig = SpitfireCockpit.AddSkyBounce(
            root, hood, armour, reflector,
            floodPosition: null,
            aircraftId: "spitfire-mk14",
            eyePosition: new Vector3(eyeX, eyeY, eyeZ),
            mirrorPane: mirrorPane);
        root.Name = "CockpitInteriorHero";
        parent.AddChild(root);
        GD.Print("[cockpit] Spitfire F Mk XIVe 3D panel active");
        var cockpit = new SpitfireMk14Cockpit(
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
            new SpitfireCockpit.CanopyWeatherRig(
                weatherGlassList.ToArray(),
                new Vector3(eyeX, eyeY, eyeZ),
                updatePassiveLightColor: true,
                cockpitRoot: root),
            canopyGlassList.ToArray());
        if (mirrorPane is not null && mirrorViewport is not null)
        {
            SpitfireCockpit.MirrorGlassCorners(root, mirrorPane, cockpit._mirrorGlassCorners);
            cockpit._hasMirrorGlassCorners = true;
            cockpit._mirrorRig = mirrorCamera is null ? null : new RearViewMirrorRig(mirrorViewport, mirrorCamera);
            root.AddChild(CockpitMirrorDriver.Create(cockpit));
        }
        return cockpit;
    }

    public void SetActive(bool active)
    {
        _cockpitActive = active;
        _weatherRig.SetCockpitActive(active);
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

    private static void SetGlass(MeshInstance3D mesh, float opacity, bool reflector, int priority)
    {
        var material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/cockpit_glass.gdshader"),
            RenderPriority = priority,
        };
        material.SetShaderParameter("opacity", opacity);
        material.SetShaderParameter("reflector", reflector);
        mesh.MaterialOverride = material;
        mesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
    }

    private static void SetFinishes(MeshInstance3D structure)
    {
        Shader shader = GD.Load<Shader>("res://assets/shaders/cockpit_finish.gdshader");
        for (int i = 0; i < structure.Mesh.GetSurfaceCount(); i++)
        {
            var finish = structure.Mesh.SurfaceGetMaterial(i)?.ResourceName.ToString() switch
            {
                "CockpitCrackle" => (new Color("#282a28"), new Color("#85877a"), 0.70f, 0.06f, 0.37f),
                "CockpitBlind" => (new Color("#1c1e1d"), new Color("#76786c"), 0.72f, 0.04f, 0.41f),
                "CockpitPaint" => (new Color("#717b52"), new Color("#b4b1a0"), 0.58f, 0.12f, 0.19f),
                "CockpitFrame" => (new Color("#606949"), new Color("#aba998"), 0.49f, 0.18f, 0.19f),
                "CockpitBakelite" => (new Color("#332e28"), new Color("#675440"), 0.46f, 0.00f, 0.29f),
                "CockpitResin" => (new Color("#623924"), new Color("#9c7860"), 0.47f, 0.03f, 0.27f),
                "CockpitWebbing" => (new Color("#958460"), new Color("#c7b58a"), 0.83f, 0.00f, 0.45f),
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
            structure.SetSurfaceOverrideMaterial(i, material);
        }
    }

    private void SyncCanopyGlassAtmosphere()
    {
        int atmoRev = World.SkyAtmosphereModel.CurrentRevision;
        if (_lastCanopyAtmosphereRevision != atmoRev)
        {
            _lastCanopyAtmosphereRevision = atmoRev;
            for (int i = 0; i < _canopyGlassMaterials.Length; i++)
            {
                World.SkyAtmosphereApplier.ApplyToCanopyMaterial(_canopyGlassMaterials[i]);
            }
        }
    }

    public void SyncAtmosphere()
    {
        _lightingRig.Update(World.SkyAtmosphereModel.Current.SunElevationDegrees);
        SyncCanopyGlassAtmosphere();
        if (_mirrorViewport is not null && _mirrorCamera is not null && _cockpitActive && Root.Visible
            && !SpitfireCockpit.MirrorDisabledForDiagnostics)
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
        if (_mixtureLever is not null)
        {
            _mixtureLever.RotationDegrees = new Vector3(levers.MixturePitchDeg, 0.0f, 0.0f);
        }
        SpitfireCockpitMotionModel.UndercarriageState gear =
            SpitfireCockpitMotionModel.ComputeUndercarriageState(gearPosition);
        if (_chassisSelector is not null)
        {
            _chassisSelector.RotationDegrees = new Vector3(gear.SelectorPitchDeg, 0.0f, 0.0f);
        }
        ApplyGearLampState(gear);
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
        SyncCanopyGlassAtmosphere();
        _weatherRig.Update(sim);
        if ((sim.AirframeDamage.EquipmentFailures & EquipmentFailureFlags.Instruments) == 0)
        {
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
            SetAngle("NeedleBoost", Linear(boost, -4, 24));
            SetAngle("NeedleCoolant", Linear(sim.CoolantC, 0, 150));
            SetAngle("NeedleOilTemp", Linear(sim.OilC, 0, 120));

            // The sim has one fuel store. Display the full 96 imp gal internal
            // installation; the XIV's 30/90 gal slipper tanks are not modelled.
            double fraction = sim.State.FuelKg / sim.Definition.FuelMassKg;
            SetAngle("NeedleFuel", Linear(Math.Clamp(96 * fraction, 0, 96), 0, 96, -80, 80));
            if (_fuelPressureLamp is not null)
            {
                bool elecOk = (sim.AirframeDamage.EquipmentFailures & EquipmentFailureFlags.Electrical) == 0;
                bool lit = elecOk && (sim.EngineRpm < 300.0 || sim.EngineFuelStarvedAt(0));
                _fuelPressureLamp.EmissionEnergyMultiplier = lit ? 0.62f : 0.0f;
            }
        }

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

        SpitfireCockpitMotionModel.UndercarriageState gear =
            SpitfireCockpitMotionModel.ComputeUndercarriageState(sim.GearPosition);
        if (_chassisSelector is not null)
        {
            _chassisSelector.RotationDegrees = new Vector3(gear.SelectorPitchDeg, 0.0f, 0.0f);
        }
        ApplyGearLampState(gear);

        if (_flapLever is not null)
        {
            _flapLever.RotationDegrees = new Vector3(
                SpitfireCockpitMotionModel.ComputeFlapLeverDeg(sim.FlapPosition), 0.0f, 0.0f);
        }
    }

    private void ApplyGearLampState(SpitfireCockpitMotionModel.UndercarriageState gear)
    {
        int lampStateCode = (int)gear.LampState;
        if (lampStateCode == _lastGearLampState)
        {
            return;
        }
        _lastGearLampState = lampStateCode;
        if (_gearUpLampMat is not null)
        {
            _gearUpLampMat.EmissionEnergyMultiplier = gear.UpLit ? SpitfireCockpit.GearUpLampLitEnergy : 0.0f;
            _gearUpLampMat.AlbedoColor = gear.UpLit
                ? new Color(1.0f, 0.92f, 0.88f)
                : new Color(0.14f, 0.12f, 0.12f);
        }
        if (_gearDownLampMat is not null)
        {
            _gearDownLampMat.EmissionEnergyMultiplier = gear.DownLit ? SpitfireCockpit.GearDownLampLitEnergy : 0.0f;
            _gearDownLampMat.AlbedoColor = gear.DownLit
                ? new Color(0.88f, 1.0f, 0.90f)
                : new Color(0.11f, 0.13f, 0.11f);
        }
    }

    public void StepMirror(double delta)
    {
        if (_mirrorViewport is null || _mirrorCamera is null || SpitfireCockpit.MirrorDisabledForDiagnostics)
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
