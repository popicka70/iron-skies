using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game;

/// <summary>Render-only telemetry for individual fighter instrument fits.</summary>
internal sealed class FighterCockpit
{
    private static readonly double[] SpeedMarks = [100, 150, 200, 300, 400, 500, 600, 700, 750];
    private static readonly float[] SpeedAngles = [-144, -132, -110, -60, -8, 44, 94, 132, 150];
    private static readonly double[] ClimbMarks = [-30, -20, -10, -5, 0, 5, 10, 20, 30];
    private static readonly float[] ClimbAngles = [-139, -107, -71, -43, 0, 43, 71, 107, 139];
    private static readonly string[] CommonMovingNodes =
    [
        "NeedleAirspeed", "NeedleAltitude", "NeedleAltitudeThousands", "NeedleClimb",
        "SlipBall", "DirectionCard", "NeedleRpm", "NeedleBoost", "NeedleOilTemp", "NeedleFuel",
    ];
    private static readonly string[] Bf109MovingNodes = ["NeedleTurn", "CompassCard", "NeedleCoolant"];
    private static readonly string[] Fw190FlapNodes = ["FlapRetracted", "FlapTakeoff", "FlapLanding"];
    private static readonly string[] ShadowNodes = ["CabinShadowTub", "CabinShadowPanel", "CabinShadowHeadPlate"];

    private readonly bool _fw190;
    private readonly Dictionary<string, Node3D> _moving;
    private readonly ShaderMaterial _horizon;
    private readonly Vector3 _slipCenter;
    private readonly StandardMaterial3D _gearUp;
    private readonly StandardMaterial3D _gearDown;
    private readonly StandardMaterial3D[] _flapLamps;
    private double _untilNextSample;

    private FighterCockpit(Node3D root, bool fw190, Dictionary<string, Node3D> moving, ShaderMaterial horizon,
        StandardMaterial3D gearUp, StandardMaterial3D gearDown, StandardMaterial3D[] flapLamps)
    {
        Root = root;
        _fw190 = fw190;
        _moving = moving;
        _horizon = horizon;
        _slipCenter = moving["SlipBall"].Position;
        _gearUp = gearUp;
        _gearDown = gearDown;
        _flapLamps = flapLamps;
    }

    public Node3D Root { get; }

    public static FighterCockpit? Load(Node3D parent, string aircraftId)
    {
        bool fw190 = aircraftId == "fw190-a8";
        string path = $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_cockpit.glb";
        if (ResourceLoader.Load<PackedScene>(path) is not PackedScene packed)
        {
            GD.PushError($"[cockpit] Could not load {path}; retaining legacy panel.");
            return null;
        }

        Node3D root = packed.Instantiate<Node3D>();
        var moving = new Dictionary<string, Node3D>();
        foreach (string name in fw190 ? CommonMovingNodes : [.. CommonMovingNodes, .. Bf109MovingNodes])
        {
            if (root.FindChild(name, true, false) is not MeshInstance3D node)
            {
                GD.PushError($"[cockpit] {path} is missing {name}; retaining legacy panel.");
                root.Free();
                return null;
            }
            node.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            moving.Add(name, node);
        }

        MeshInstance3D? Mesh(string name) => root.FindChild(name, true, false) as MeshInstance3D;
        var rearArmour = Mesh("RearArmourPane");
        if (Mesh("HorizonBall") is not { } horizonMesh || Mesh("CockpitStructure") is not { } structure
            || Mesh("HoodPane") is not { } hood || Mesh("ArmourPane") is not { } armour
            || (!fw190 && rearArmour is null) || Mesh("ReflectorPane") is not { } reflector
            || Mesh("GaugeGlazing") is not { } gauges || Mesh("GearUp") is not { } gearUpMesh
            || Mesh("GearDownLeft") is not { } gearDownLeft || Mesh("GearDownRight") is not { } gearDownRight)
        {
            GD.PushError($"[cockpit] {path} is missing a glazing, indicator or panel mesh; retaining legacy panel.");
            root.Free();
            return null;
        }

        var horizon = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/cockpit_horizon.gdshader") };
        horizonMesh.MaterialOverride = horizon;
        horizonMesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        Shader passiveGlass = GD.Load<Shader>("res://assets/shaders/cockpit_passive_glass.gdshader");
        SetPassiveGlazing(hood, passiveGlass, 0.014f, 0);
        SetPassiveGlazing(armour, passiveGlass, 0.038f, 1);
        if (rearArmour is not null)
        {
            SetPassiveGlazing(rearArmour, passiveGlass, 0.038f, 1);
        }
        SetPassiveGlazing(gauges, passiveGlass, 0.013f, 1);
        SpitfireCockpit.SetGlass(reflector, 0.045f, true, 2);
        SpitfireCockpit.SetFinishes(structure, microNormal: false);
        foreach (string name in ShadowNodes)
        {
            if (Mesh(name) is not { } proxy)
            {
                GD.PushError($"[cockpit] {path} is missing {name}; retaining legacy panel.");
                root.Free();
                return null;
            }
            proxy.CastShadow = GeometryInstance3D.ShadowCastingSetting.ShadowsOnly;
        }
        structure.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        SpitfireCockpit.AddSkyBounce(root, hood, armour, reflector);

        var gearUp = CreateLamp(new Color("#b92b20"));
        var gearDown = CreateLamp(new Color("#3d995c"));
        gearUpMesh.MaterialOverride = gearUp;
        gearDownLeft.MaterialOverride = gearDown;
        gearDownRight.MaterialOverride = gearDown;
        StandardMaterial3D[] flapLamps = fw190
            ? [CreateLamp(new Color("#3d995c")), CreateLamp(new Color("#d0a11b")), CreateLamp(new Color("#d0a11b"))]
            : [];
        for (int i = 0; i < flapLamps.Length; i++)
        {
            if (Mesh(Fw190FlapNodes[i]) is not { } lamp)
            {
                GD.PushError($"[cockpit] {path} is missing {Fw190FlapNodes[i]}; retaining legacy panel.");
                root.Free();
                return null;
            }
            lamp.MaterialOverride = flapLamps[i];
            lamp.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        }
        root.Name = "CockpitInteriorHero";
        parent.AddChild(root);
        GD.Print($"[cockpit] {(fw190 ? "Fw 190 A-8" : "Bf 109 G-6")} 3D panel active");
        return new FighterCockpit(root, fw190, moving, horizon, gearUp, gearDown, flapLamps);
    }

    private static StandardMaterial3D CreateLamp(Color colour) => new()
    {
        AlbedoColor = colour.Darkened(0.65f),
        Roughness = 0.32f,
        Emission = colour,
        EmissionEnergyMultiplier = 0.62f,
    };

    private static void SetPassiveGlazing(MeshInstance3D mesh, Shader shader, float opacity, int priority)
    {
        var material = new ShaderMaterial { Shader = shader, RenderPriority = priority };
        material.SetShaderParameter("opacity", opacity);
        mesh.MaterialOverride = material;
        mesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
    }

    public void UpdateFrom(AircraftSimulator sim, double delta)
    {
        // Avoid resending instrument transforms to the renderer on every uncapped frame.
        _untilNextSample -= delta;
        if (_untilNextSample > 0)
        {
            return;
        }
        _untilNextSample = Math.Max(0, _untilNextSample + 1.0 / 120.0);

        double ias = Math.Sqrt(2.0 * sim.Telemetry.DynamicPressurePa / Isa.SeaLevelDensityKgM3) * 3.6;
        SetAngle("NeedleAirspeed", _fw190 ? Linear(ias, 0, 900, 0, 432) : Interpolate(ias, SpeedMarks, SpeedAngles));
        double metres = sim.State.AltitudeMeters;
        SetAngle("NeedleAltitude", (float)(metres % 1000 / 1000 * 360));
        SetAngle("NeedleAltitudeThousands", (float)(metres % 10000 / 10000 * 360));
        SetAngle("NeedleClimb", Interpolate(sim.State.VelocityEnu.Z, ClimbMarks, ClimbAngles));

        Basis basis = SimBridge.ToGodot(sim.State.Orientation);
        float heading = Mathf.RadToDeg(Mathf.Atan2(-basis.Z.X, basis.Z.Z));
        SetAngle("DirectionCard", -heading);
        float pitch = Mathf.Asin(Mathf.Clamp(-basis.Z.Y, -1, 1));
        float roll = Mathf.Atan2(-basis.X.Y, basis.Y.Y);
        _horizon.SetShaderParameter("pitch", Mathf.Clamp(pitch * 1.35f, -0.8f, 0.8f));
        _horizon.SetShaderParameter("roll", roll);
        float slip = (float)Math.Clamp(sim.Telemetry.BetaRad / 0.14, -1.0, 1.0);
        _moving["SlipBall"].Position = _slipCenter + new Vector3(slip * 0.014f, slip * slip * 0.003f, 0);

        SetAngle("NeedleRpm", Linear(sim.EngineRpm, 500, _fw190 ? 3000 : 3500));
        // ata is absolute technical atmospheres (1 kgf/cm²), not gauge pressure.
        SetAngle("NeedleBoost", Linear(sim.ManifoldPressureInHg * (3386.389 / 98066.5), 0.6, 1.8));
        SetAngle("NeedleOilTemp", Linear(sim.OilC, 0, _fw190 ? 130 : 120));
        SetAngle("NeedleFuel", Linear(sim.State.FuelKg / sim.Definition.FuelMassKg, 0, 1));
        _gearUp.EmissionEnabled = sim.GearPosition <= 0.005;
        _gearDown.EmissionEnabled = sim.GearPosition >= 0.995;
        if (_fw190)
        {
            _flapLamps[0].EmissionEnabled = sim.FlapPosition <= 0.005;
            _flapLamps[1].EmissionEnabled = Math.Abs(sim.FlapPosition - 0.20) <= 0.02;
            _flapLamps[2].EmissionEnabled = sim.FlapPosition >= 0.995;
        }
        else
        {
            SetAngle("CompassCard", -heading);
            SetAngle("NeedleTurn", Linear(sim.State.AngularVelocityBody.Z, -0.10472, 0.10472, -45, 45));
            SetAngle("NeedleCoolant", Linear(sim.CoolantC, 40, 140));
        }
    }

    private void SetAngle(string name, float clockwiseDegrees) =>
        _moving[name].RotationDegrees = new Vector3(0, 0, -clockwiseDegrees);

    private static float Linear(double v, double lo, double hi, float start = -135, float end = 135) =>
        Mathf.Lerp(start, end, (float)Math.Clamp((v - lo) / (hi - lo), 0, 1));

    private static float Interpolate(double value, double[] marks, float[] angles)
    {
        for (int i = 1; i < marks.Length; i++)
        {
            if (value <= marks[i])
            {
                return Linear(value, marks[i - 1], marks[i], angles[i - 1], angles[i]);
            }
        }
        return angles[^1];
    }
}
