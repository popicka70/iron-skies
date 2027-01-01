using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game;

/// <summary>Render-only sensors and material bindings for the Tempest V Gyro Gunsight fit.</summary>
internal sealed class TempestCockpit : IShowcaseHeroCockpit
{
    private static readonly StringName HorizonPitchParam = "pitch";
    private static readonly StringName HorizonRollParam = "roll";
    private static readonly double[] AirspeedMarks = [40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480];
    private static readonly float[] AirspeedAngles = [-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150];
    private const double FeetPerMeter = 3.280839895;

    private readonly Dictionary<string, Node3D> _moving;
    private readonly Dictionary<string, Basis> _restBasis = new(StringComparer.Ordinal);
    private readonly ShaderMaterial _horizon;
    private readonly Vector3 _slipCenter;
    private readonly Vector3 _flapRest;
    private readonly Node3D? _hoodPane;
    private readonly Vector3 _hoodRest;
    private readonly Node3D? _controlColumn;
    private readonly Node3D? _pedalLeft;
    private readonly Node3D? _pedalRight;
    private readonly Vector3 _pedalLeftRest;
    private readonly Vector3 _pedalRightRest;
    private readonly Node3D? _throttleLever;
    private readonly Node3D? _propLever;
    private readonly Node3D? _elevatorTrimWheel;
    private readonly Node3D? _flapLever;
    private readonly Node3D? _gearLever;
    private readonly SpitfireCockpit.CockpitLightingRig _lightingRig;
    private readonly SpitfireCockpit.CanopyWeatherRig _weatherRig;
    private readonly ShaderMaterial[] _canopyGlassMaterials;
    private int _lastCanopyAtmosphereRevision;
    private readonly StandardMaterial3D? _fuelPressureLamp;
    private readonly StandardMaterial3D? _powerFailureLamp;

    private TempestCockpit(
        Node3D root,
        Dictionary<string, Node3D> moving,
        ShaderMaterial horizon,
        Node3D? hoodPane,
        SpitfireCockpit.CockpitLightingRig lightingRig,
        SpitfireCockpit.CanopyWeatherRig weatherRig,
        ShaderMaterial[] canopyGlassMaterials)
    {
        Root = root;
        _moving = moving;
        foreach (KeyValuePair<string, Node3D> kv in moving)
        {
            _restBasis[kv.Key] = kv.Value.Basis;
        }
        _horizon = horizon;
        _slipCenter = moving["SlipBall"].Position;
        _flapRest = moving.TryGetValue("NeedleFlap", out Node3D? flapNeedle) ? flapNeedle.Position : Vector3.Zero;
        _hoodPane = hoodPane;
        _hoodRest = hoodPane?.Position ?? Vector3.Zero;
        _lightingRig = lightingRig;
        _weatherRig = weatherRig;
        _canopyGlassMaterials = canopyGlassMaterials;
        _lastCanopyAtmosphereRevision = World.SkyAtmosphereModel.CurrentRevision;
        _controlColumn = root.FindChild("ControlColumn", true, false) as Node3D;
        _pedalLeft = root.FindChild("RudderPedalLeft", true, false) as Node3D;
        _pedalRight = root.FindChild("RudderPedalRight", true, false) as Node3D;
        _pedalLeftRest = _pedalLeft?.Position ?? Vector3.Zero;
        _pedalRightRest = _pedalRight?.Position ?? Vector3.Zero;
        _throttleLever = root.FindChild("ThrottleLever", true, false) as Node3D;
        _propLever = root.FindChild("PropLever", true, false) as Node3D;
        _elevatorTrimWheel = root.FindChild("ElevatorTrimWheel", true, false) as Node3D;
        _flapLever = root.FindChild("FlapLever", true, false) as Node3D;
        _gearLever = root.FindChild("GearLever", true, false) as Node3D;
        if (root.FindChild("FuelPressureWarningLamp", true, false) is MeshInstance3D fuelLamp)
        {
            _fuelPressureLamp = CreateLamp(new Color("#c62f22"));
            fuelLamp.MaterialOverride = _fuelPressureLamp;
            fuelLamp.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        }
        if (root.FindChild("PowerFailureWarningLamp", true, false) is MeshInstance3D powerLamp)
        {
            _powerFailureLamp = CreateLamp(new Color("#c62f22"));
            powerLamp.MaterialOverride = _powerFailureLamp;
            powerLamp.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        }
    }

    private const float LampLitEmissionEnergy = 0.62f;

    private static StandardMaterial3D CreateLamp(Color colour) => new()
    {
        AlbedoColor = colour.Darkened(0.65f),
        Roughness = 0.32f,
        EmissionEnabled = true,
        Emission = colour,
        EmissionEnergyMultiplier = 0.0f,
    };

    public Node3D Root { get; }

    public static TempestCockpit? Load(Node3D parent, string path)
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
        if (root.FindChild("NeedleFlap", true, false) is Node3D flapNode)
        {
            if (flapNode is GeometryInstance3D flapGeom)
            {
                flapGeom.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            }
            moving.Add("NeedleFlap", flapNode);
        }

        if (root.FindChild("HorizonBall", true, false) is not MeshInstance3D horizonMesh
            || root.FindChild("CockpitStructure", true, false) is not MeshInstance3D structure
            || root.FindChild("HoodPane", true, false) is not MeshInstance3D hood
            || root.FindChild("ArmourPane", true, false) is not MeshInstance3D armour
            || root.FindChild("ReflectorPane", true, false) is not MeshInstance3D reflector
            || root.FindChild("CabinShadow", true, false) is not MeshInstance3D cabinShadow)
        {
            GD.PushError($"[cockpit] {path} is missing a glazing, panel or shadow mesh; retaining legacy panel.");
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
        SpitfireCockpit.SetGlass(reflector, 0.045f, true, 2, gyroPattern: true);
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
        cabinShadow.CastShadow = GeometryInstance3D.ShadowCastingSetting.ShadowsOnly;
        structure.CastShadow = GeometryInstance3D.ShadowCastingSetting.On;
        SpitfireCockpit.SetFinishes(structure);
        (float eyeX, float eyeY, float eyeZ) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum("tempest-v");
        Vector3 eyePos = new(eyeX, eyeY, eyeZ);
        SpitfireCockpit.CockpitLightingRig lightingRig = SpitfireCockpit.AddSkyBounce(
            root, hood, armour, reflector, new Vector3(0.0f, 0.60f, -0.08f), aircraftId: "tempest-v", eyePosition: eyePos);
        root.Name = "CockpitInteriorHero";
        parent.AddChild(root);
        GD.Print("[cockpit] Tempest V 3D panel active");
        return new TempestCockpit(
            root, moving, horizon, hood, lightingRig,
            new SpitfireCockpit.CanopyWeatherRig(
                weatherGlassList.ToArray(),
                eyePos,
                updatePassiveLightColor: true,
                cockpitRoot: root),
            canopyGlassList.ToArray());
    }

    public void SetActive(bool active)
    {
        Root.Visible = active;
        _weatherRig.SetCockpitActive(active);
        if (!active)
        {
            Root.Position = Vector3.Zero;
        }
    }

    public void SetPanelOffset(Vector3 offset) => Root.Position = offset;

    public void SetCanopySlideOffset(float aftMeters)
    {
        if (_hoodPane is not null)
        {
            _hoodPane.Position = _hoodRest + new Vector3(0.0f, 0.0f, aftMeters);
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
    }

    public void UpdateFrom(AircraftSimulator sim, double? trueHeadingDegrees) =>
        UpdateFrom(sim, 0.0, Controls.Neutral, trueHeadingDegrees);

    public void UpdateFrom(AircraftSimulator sim, double delta, Controls controls, double? trueHeadingDegrees)
    {
        _lightingRig.Update(World.SkyAtmosphereModel.Current.SunElevationDegrees);
        SyncCanopyGlassAtmosphere();
        _weatherRig.Update(sim);
        EquipmentFailureFlags eqFail = sim.AirframeDamage.EquipmentFailures;
        if ((eqFail & EquipmentFailureFlags.Instruments) == 0)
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

            SetAngle("NeedleRpm", Linear(sim.EngineRpm, 0, 3700));
            double boost = (sim.ManifoldPressureInHg - 29.92126) * 0.491154;
            SetAngle("NeedleBoost", Linear(boost, -4, 20));
            SetAngle("NeedleCoolant", Linear(sim.CoolantC, 0, 150));
            SetAngle("NeedleOilTemp", Linear(sim.OilC, 0, 120));
            if (_moving.TryGetValue("NeedleFlap", out Node3D? flapNeedle))
            {
                flapNeedle.Position = _flapRest + new Vector3(0.0f, -(float)Math.Clamp(sim.FlapPosition, 0.0, 1.0) * 0.042f, 0.0f);
            }

            // The sim has one fuel store; project its fraction onto the main-tank scale.
            double fraction = sim.State.FuelKg / sim.Definition.FuelMassKg;
            SetAngle("NeedleFuel", Linear(76 * fraction, 0, 76));
            if (_fuelPressureLamp is not null)
            {
                bool lit = sim.EngineRpm < 300.0 || sim.EngineFuelStarvedAt(0);
                _fuelPressureLamp.EmissionEnergyMultiplier = lit ? LampLitEmissionEnergy : 0.0f;
            }
            if (_powerFailureLamp is not null)
            {
                bool lit = sim.EngineRpm < 300.0 || (eqFail & EquipmentFailureFlags.Electrical) != 0;
                _powerFailureLamp.EmissionEnergyMultiplier = lit ? LampLitEmissionEnergy : 0.0f;
            }
        }
        UpdateControls(controls, sim.EngineRpm, sim.Definition.IdleRpm, sim.Definition.MaxRpm, sim.FlapPosition, sim.GearPosition);
    }

    public void UpdateShowcaseIndicators(
        double elevator, double aileron, double rudder,
        double throttle, double rpm, double flapPosition, double gearPosition)
    {
        var controls = new Controls { Elevator = elevator, Aileron = aileron, Rudder = rudder, Throttle = throttle };
        UpdateControls(controls, rpm, 600.0, 3700.0, flapPosition, gearPosition);
        if (_moving.TryGetValue("NeedleFlap", out Node3D? flapNeedle))
        {
            flapNeedle.Position = _flapRest + new Vector3(0.0f, -(float)Math.Clamp(flapPosition, 0.0, 1.0) * 0.042f, 0.0f);
        }
    }

    private void UpdateControls(
        Controls controls, double rpm, double idleRpm, double maxRpm, double flapPosition, double gearPosition)
    {
        if (_controlColumn is not null)
        {
            SpitfireCockpitMotionModel.StickAngles stick =
                SpitfireCockpitMotionModel.ComputeStickAnglesDeg(controls.Elevator, controls.Aileron);
            _controlColumn.RotationDegrees = new Vector3(stick.ColumnPitchDeg, 0.0f, stick.SpadeRollDeg * 0.6f);
        }
        if (_pedalLeft is not null || _pedalRight is not null)
        {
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
        }
        if (_throttleLever is not null || _propLever is not null)
        {
            SpitfireCockpitMotionModel.EngineLeverAngles levers =
                SpitfireCockpitMotionModel.ComputeEngineLeversDeg(controls.Throttle, rpm, idleRpm, maxRpm, controls.Mixture);
            if (_throttleLever is not null)
            {
                _throttleLever.RotationDegrees = new Vector3(levers.ThrottlePitchDeg, 0.0f, 0.0f);
            }
            if (_propLever is not null)
            {
                _propLever.RotationDegrees = new Vector3(levers.PropPitchDeg, 0.0f, 0.0f);
            }
        }
        if (_elevatorTrimWheel is not null)
        {
            SpitfireCockpitMotionModel.TrimAngles trim =
                SpitfireCockpitMotionModel.ComputeTrimAnglesDeg(controls.TrimElevator, controls.TrimRudder);
            _elevatorTrimWheel.RotationDegrees = new Vector3(trim.ElevatorWheelDeg, 0.0f, 0.0f);
        }
        if (_flapLever is not null)
        {
            _flapLever.RotationDegrees = new Vector3(SpitfireCockpitMotionModel.ComputeFlapLeverDeg(flapPosition), 0.0f, 0.0f);
        }
        if (_gearLever is not null)
        {
            _gearLever.RotationDegrees = new Vector3((float)(gearPosition * 50.0 - 25.0), 0.0f, 0.0f);
        }
    }

    private void SetAngle(string name, float clockwiseDegrees)
    {
        Node3D node = _moving[name];
        if (_restBasis.TryGetValue(name, out Basis rest))
        {
            node.Basis = rest * new Basis(Vector3.Back, -Mathf.DegToRad(clockwiseDegrees));
        }
        else
        {
            node.RotationDegrees = new Vector3(0, 0, -clockwiseDegrees);
        }
    }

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
