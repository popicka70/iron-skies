using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game;

/// <summary>Render-only sensors and material bindings for the Tempest V Gyro Gunsight fit.</summary>
internal sealed class TempestCockpit : IHeroCockpit
{
    private static readonly double[] AirspeedMarks = [40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480];
    private static readonly float[] AirspeedAngles = [-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150];
    private const double FeetPerMeter = 3.280839895;

    private readonly Dictionary<string, Node3D> _moving;
    private readonly ShaderMaterial _horizon;
    private readonly Vector3 _slipCenter;
    private readonly SpitfireCockpit.CockpitLightingRig _lightingRig;
    private readonly SpitfireCockpit.CanopyWeatherRig _weatherRig;
    private readonly StandardMaterial3D? _fuelPressureLamp;
    private readonly StandardMaterial3D? _powerFailureLamp;

    private TempestCockpit(
        Node3D root,
        Dictionary<string, Node3D> moving,
        ShaderMaterial horizon,
        SpitfireCockpit.CockpitLightingRig lightingRig,
        SpitfireCockpit.CanopyWeatherRig weatherRig)
    {
        Root = root;
        _moving = moving;
        _horizon = horizon;
        _slipCenter = moving["SlipBall"].Position;
        _lightingRig = lightingRig;
        _weatherRig = weatherRig;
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

    private static StandardMaterial3D CreateLamp(Color colour) => new()
    {
        AlbedoColor = colour.Darkened(0.65f),
        Roughness = 0.32f,
        Emission = colour,
        EmissionEnergyMultiplier = 0.62f,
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
        var weatherGlassList = new List<ShaderMaterial>(3)
        {
            FighterCockpit.SetPassiveGlazing(hood, passiveGlass, 0.016f, 0),
            FighterCockpit.SetPassiveGlazing(armour, passiveGlass, 0.045f, 1),
        };
        SpitfireCockpit.SetGlass(reflector, 0.045f, true, 2, gyroPattern: true);
        if (root.FindChild("QuarterPanes", true, false) is MeshInstance3D quarter)
        {
            weatherGlassList.Add(FighterCockpit.SetPassiveGlazing(quarter, passiveGlass, 0.019f, 0));
        }
        if (root.FindChild("GaugeGlazing", true, false) is MeshInstance3D gauges)
        {
            FighterCockpit.SetPassiveGlazing(gauges, passiveGlass, 0.016f, 1);
        }
        cabinShadow.CastShadow = GeometryInstance3D.ShadowCastingSetting.ShadowsOnly;
        structure.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        SpitfireCockpit.SetFinishes(structure);
        SpitfireCockpit.CockpitLightingRig lightingRig = SpitfireCockpit.AddSkyBounce(
            root, hood, armour, reflector, new Vector3(0.0f, 0.60f, -0.08f));
        root.Name = "CockpitInteriorHero";
        parent.AddChild(root);
        GD.Print("[cockpit] Tempest V 3D panel active");
        (float eyeX, float eyeY, float eyeZ) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum("tempest-v");
        return new TempestCockpit(
            root, moving, horizon, lightingRig,
            new SpitfireCockpit.CanopyWeatherRig(
                weatherGlassList.ToArray(),
                new Vector3(eyeX, eyeY, eyeZ),
                updatePassiveLightColor: true));
    }

    public void SyncAtmosphere() =>
        _lightingRig.Update(World.SkyAtmosphereModel.Current.SunElevationDegrees);

    public void UpdateFrom(AircraftSimulator sim, double? trueHeadingDegrees)
    {
        _lightingRig.Update(World.SkyAtmosphereModel.Current.SunElevationDegrees);
        _weatherRig.Update(sim);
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
        _horizon.SetShaderParameter("pitch", Mathf.Clamp(pitch * 1.35f, -0.8f, 0.8f));
        _horizon.SetShaderParameter("roll", roll);
        SetAngle("NeedleTurn", Linear(sim.State.AngularVelocityBody.Z, -0.10472, 0.10472, -45, 45));

        // Sideslip angle is only a proxy for a ball's lateral specific force.
        float slip = (float)Math.Clamp(sim.Telemetry.BetaRad / 0.14, -1.0, 1.0);
        _moving["SlipBall"].Position = _slipCenter + new Vector3(slip * 0.023f, slip * slip * 0.005f, 0);

        SetAngle("NeedleRpm", Linear(sim.EngineRpm, 0, 3700));
        double boost = (sim.ManifoldPressureInHg - 29.92126) * 0.491154;
        SetAngle("NeedleBoost", Linear(boost, -4, 20));
        SetAngle("NeedleCoolant", Linear(sim.CoolantC, 0, 150));
        SetAngle("NeedleOilTemp", Linear(sim.OilC, 0, 120));

        // The sim has one fuel store; project its fraction onto the main-tank scale.
        double fraction = sim.State.FuelKg / sim.Definition.FuelMassKg;
        SetAngle("NeedleFuel", Linear(76 * fraction, 0, 76));
        // The sim exposes no fuel-pressure or generator-failure channel; proxy both warning
        // lights with engine stopped/low rpm (AP 2458C Fig. 1 items 24-25).
        if (_fuelPressureLamp is not null)
        {
            _fuelPressureLamp.EmissionEnabled = sim.EngineRpm < 300.0;
        }
        if (_powerFailureLamp is not null)
        {
            _powerFailureLamp.EmissionEnabled = sim.EngineRpm < 300.0;
        }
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
