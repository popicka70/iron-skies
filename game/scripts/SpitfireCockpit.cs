using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game;

/// <summary>Render-only sensors and material bindings for the LF IX instrument fit.</summary>
internal sealed class SpitfireCockpit : IHeroCockpit
{
    private const uint CockpitBounceLayer = 1u << 19;
    private static readonly double[] AirspeedMarks = [40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480];
    private static readonly float[] AirspeedAngles = [-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150];
    private const double FeetPerMeter = 3.280839895;

    private readonly Dictionary<string, Node3D> _moving;
    private readonly ShaderMaterial _horizon;
    private readonly Vector3 _slipCenter;

    private SpitfireCockpit(Node3D root, Dictionary<string, Node3D> moving, ShaderMaterial horizon)
    {
        Root = root;
        _moving = moving;
        _horizon = horizon;
        _slipCenter = moving["SlipBall"].Position;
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
        SetSpitfireShowcaseGlass(hood, baseOpacity: 0.010f, fresnelGain: 0.32f, envRefl: 0.48f, roughness: 0.036f, edgeStrength: 0.0f, grimeStrength: 0.014f, reflector: false, priority: 0, localRefl: localRefl, localReflStrength: 0.90f);
        SetSpitfireShowcaseGlass(armour, baseOpacity: 0.014f, fresnelGain: 0.34f, envRefl: 0.40f, roughness: 0.028f, edgeStrength: 0.32f, grimeStrength: 0.010f, reflector: false, priority: 1, localRefl: localRefl, localReflStrength: 0.55f);
        SetSpitfireShowcaseGlass(reflector, baseOpacity: 0.004f, fresnelGain: 0.055f, envRefl: 0.14f, roughness: 0.020f, edgeStrength: 0.36f, grimeStrength: 0.0f, reflector: true, priority: 2, localRefl: null, localReflStrength: 0.0f);
        if (root.FindChild("QuarterPanes", true, false) is MeshInstance3D quarter)
        {
            SetSpitfireShowcaseGlass(quarter, baseOpacity: 0.012f, fresnelGain: 0.34f, envRefl: 0.52f, roughness: 0.040f, edgeStrength: 0.0f, grimeStrength: 0.018f, reflector: false, priority: 0, localRefl: localRefl, localReflStrength: 0.92f);
        }
        if (root.FindChild("GaugeGlazing", true, false) is MeshInstance3D gauges)
        {
            SetSpitfireShowcaseGlass(gauges, baseOpacity: 0.012f, fresnelGain: 0.24f, envRefl: 0.34f, roughness: 0.025f, edgeStrength: 0.0f, grimeStrength: 0.005f, reflector: false, priority: 1, localRefl: localRefl, localReflStrength: 0.40f);
        }
        SetSpitfireShowcaseFinishes(structure);
        AddSkyBounce(root, hood, armour, reflector);
        root.Name = "CockpitInteriorHero";
        parent.AddChild(root);
        GD.Print("[cockpit] Spitfire LF IX 3D panel active");
        return new SpitfireCockpit(root, moving, horizon);
    }

    internal static void AddSkyBounce(Node3D root, MeshInstance3D hood, MeshInstance3D armour, MeshInstance3D reflector)
    {
        foreach (Node node in root.FindChildren("*", "MeshInstance3D", true, false))
        {
            if (node is MeshInstance3D mesh && mesh != hood && mesh != armour && mesh != reflector)
            {
                mesh.Layers |= CockpitBounceLayer;
            }
        }

        // Approximate diffuse daylight entering through the rear of the hood.
        // Keep the small fill off the airframe and glass, and let the sun cast real shadows.
        root.AddChild(new OmniLight3D
        {
            Position = new Vector3(0, 0.83f, 0.17f),
            LightColor = new Color("#dde8fd"),
            LightEnergy = 0.20f,
            LightSpecular = 0.0f,
            LightCullMask = CockpitBounceLayer,
            OmniRange = 1.55f,
        });
    }

    /// <summary>Showcase-only optical Perspex &amp; Mk II combiner glass for Spitfire LF Mk IX.
    /// Leaves shared <see cref="SetGlass"/> untouched for all other aircraft.</summary>
    private static void SetSpitfireShowcaseGlass(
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
                "CockpitCrackle" => (new Color("#1d1f1e"), new Color("#7c7e76"), 0.70f, 0.05f, 0.48f, 640.0f, 0.16f, 0.38f, 0.0f, 0.0f),
                "CockpitBlind" => (new Color("#141615"), new Color("#6e7068"), 0.74f, 0.04f, 0.52f, 680.0f, 0.14f, 0.34f, 0.0f, 0.0f),
                "CockpitPaint" => (new Color("#5e6b54"), new Color("#a8aaa0"), 0.56f, 0.12f, 0.18f, 420.0f, 0.28f, 0.64f, 0.0f, 0.0f),
                "CockpitFrame" => (new Color("#4e5a45"), new Color("#a6a89e"), 0.49f, 0.18f, 0.18f, 440.0f, 0.34f, 0.68f, 0.0f, 0.0f),
                "CockpitBakelite" => (new Color("#221c18"), new Color("#4c4034"), 0.36f, 0.02f, 0.14f, 520.0f, 0.20f, 0.48f, 0.0f, 0.0f),
                "CockpitResin" => (new Color("#572c1c"), new Color("#856048"), 0.46f, 0.03f, 0.24f, 380.0f, 0.24f, 0.46f, 0.0f, 0.0f),
                "CockpitLeather" => (new Color("#271c15"), new Color("#4c392a"), 0.64f, 0.00f, 0.34f, 560.0f, 0.22f, 0.42f, 0.0f, 0.0f),
                "CockpitWebbing" => (new Color("#8c7b56"), new Color("#beab80"), 0.86f, 0.00f, 0.22f, 480.0f, 0.10f, 0.38f, 0.65f, 0.0f),
                // Previously unwired hardware materials: eliminate uniform satin CG metal/rubber!
                "CockpitSteel" => (new Color("#666a65"), new Color("#b8bcb6"), 0.46f, 0.72f, 0.10f, 460.0f, 0.62f, 0.84f, 0.0f, 0.80f),
                "CockpitFasteners" => (new Color("#6c7068"), new Color("#c0c4bc"), 0.48f, 0.64f, 0.12f, 480.0f, 0.68f, 0.88f, 0.0f, 0.85f),
                "CockpitBrass" => (new Color("#866032"), new Color("#c89e5a"), 0.42f, 0.76f, 0.08f, 420.0f, 0.40f, 0.64f, 0.0f, 0.55f),
                "CockpitRubber" => (new Color("#242422"), new Color("#48453d"), 0.84f, 0.00f, 0.32f, 620.0f, 0.18f, 0.76f, 0.0f, 0.0f),
                "CockpitRed" => (new Color("#8c2216"), new Color("#ba7258"), 0.38f, 0.04f, 0.14f, 480.0f, 0.24f, 0.44f, 0.0f, 0.0f),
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

    internal static void SetFinishes(MeshInstance3D structure, bool microNormal = true)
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
                "CockpitRlm66" => (new Color("#545959"), new Color("#a5a496"), 0.57f, 0.12f, 0.20f),
                "CockpitRlm66Frame" => (new Color("#474d50"), new Color("#939995"), 0.49f, 0.22f, 0.21f),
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
            material.SetShaderParameter("micro_normal", microNormal);
            structure.SetSurfaceOverrideMaterial(i, material);
        }
    }

    public void UpdateFrom(AircraftSimulator sim, double? trueHeadingDegrees)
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
        _horizon.SetShaderParameter("pitch", Mathf.Clamp(pitch * 1.35f, -0.8f, 0.8f));
        _horizon.SetShaderParameter("roll", roll);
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
