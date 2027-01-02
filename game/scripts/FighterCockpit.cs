using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game;

/// <summary>Render-only telemetry for individual fighter instrument fits.</summary>
internal sealed class FighterCockpit
{
    private static readonly StringName HorizonPitchParam = "pitch";
    private static readonly StringName HorizonRollParam = "roll";
    internal enum Fit { Bf109, Bf109K4, Ju87, Komet, Fw190, Fw190D9, Mustang, Thunderbolt, Typhoon, Me262, Lightning, Airacobra, Mosquito, Wellington, Bf110, Ar234, Havoc, Ju88, Mitchell, Marauder, He111, Skytrain, Fortress, Liberator, Lancaster, Halifax, TanteJu, VvsFighter, VvsTwin, Ww1Scout, IjnFighter, IjaFighter, IjnTwin, ItalianFighter, ItalianTrimotor }

    private static readonly double[] SpeedMarks = [100, 150, 200, 300, 400, 500, 600, 700, 750];
    private static readonly float[] SpeedAngles = [-144, -132, -110, -60, -8, 44, 94, 132, 150];
    // Soviet VVS US-800 metric airspeed indicator (50-800 km/h; Spec 0115).
    private static readonly double[] VvsSpeedMarks = [50, 100, 150, 200, 300, 400, 500, 600, 700, 800];
    private static readonly float[] VvsSpeedAngles = [-144, -132, -116, -96, -54, -12, 30, 72, 112, 150];
    // Ju 52/3m Betriebsanleitung p977: Fahrtmesser 50-350 km/h.
    private static readonly double[] Ju52SpeedMarks = [50, 100, 150, 200, 250, 300, 350];
    private static readonly float[] Ju52SpeedAngles = [-144, -95, -46, 3, 52, 101, 150];
    // Bf 109 K-4 Part 9A §III.1: ASI range 100-900 km/h and boost 0.6-2.0 ata (G-6 stays on 100-750 / 0.6-1.8).
    private static readonly double[] K4SpeedMarks = [100, 150, 200, 300, 400, 500, 600, 700, 800, 900];
    private static readonly float[] K4SpeedAngles = [-144, -132, -114, -76, -36, 4, 44, 82, 118, 150];
    private static readonly double[] K4BoostMarks = [0.6, 1.8, 2.0];
    private static readonly float[] K4BoostAngles = [-135, 135, 158];
    private static readonly double[] He111SpeedMarks = [80, 100, 150, 200, 250, 300, 350, 400, 450, 500, 550];
    private static readonly float[] He111SpeedAngles = [-144, -130, -96, -62, -28, 6, 40, 74, 108, 134, 150];
    private static readonly double[] ClimbMarks = [-30, -20, -10, -5, 0, 5, 10, 20, 30];
    private static readonly double[] KometClimbMarks = [-80, -40, -20, -10, 0, 10, 20, 40, 80];
    private static readonly double[] Ju88ClimbMarks = [-15, -10, -5, -2.5, 0, 2.5, 5, 10, 15];
    private static readonly float[] ClimbAngles = [-139, -107, -71, -43, 0, 43, 71, 107, 139];
    private static readonly double[] UsClimbMarks = [-6000, -4000, -2000, -1000, 0, 1000, 2000, 4000, 6000];
    private static readonly double[] RafSpeedMarks = [40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480];
    private static readonly float[] RafSpeedAngles = [-144, -129, -110, -82, -51, -19, 13, 44, 75, 103, 128, 150];
    private static readonly string[] CommonMovingNodes =
    [
        "NeedleAirspeed", "NeedleAltitude", "NeedleAltitudeThousands", "NeedleClimb",
        "SlipBall", "DirectionCard", "NeedleRpm", "NeedleBoost", "NeedleOilTemp", "NeedleFuel",
    ];
    private static readonly string[] Bf109MovingNodes = ["NeedleTurn", "CompassCard", "NeedleCoolant"];
    private static readonly string[] Bf109K4MovingNodes = ["NeedleCoolant"];
    private static readonly string[] MustangMovingNodes = [.. Bf109MovingNodes, "NeedleFuelRight"];
    private static readonly string[] ThunderboltMovingNodes = ["NeedleTurn", "CompassCard"];
    private static readonly string[] TyphoonMovingNodes = [.. Bf109MovingNodes, "NeedleFlap"];
    private static readonly string[] VvsOptionalMovingNodes = ["NeedleCoolant", "NeedleTurn", "CompassCard"];
    private static readonly string[] Me262MovingNodes =
    [
        "NeedleAirspeed", "NeedleAltitude", "NeedleAltitudeThousands", "NeedleClimb", "SlipBall",
        "DirectionCard", "NeedleRpmLeft", "NeedleRpmRight", "NeedleFuelFront", "NeedleFuelRear",
        "NeedleGasTempLeft", "NeedleGasTempRight", "NeedleStabiliser", "NeedleRudderTrim",
    ];
    private static readonly string[] PistonTwinMovingNodes =
    [
        "NeedleAirspeed", "NeedleAltitude", "NeedleAltitudeThousands", "NeedleClimb", "SlipBall",
        "DirectionCard", "NeedleRpmLeft", "NeedleRpmRight", "NeedleBoostLeft", "NeedleBoostRight",
        "NeedleCoolantLeft", "NeedleCoolantRight", "NeedleOilTempLeft", "NeedleOilTempRight",
        "NeedlePitchTrim", "NeedleRollTrim", "NeedleYawTrim",
    ];
    private static readonly string[] PistonTriMovingNodes =
    [
        "NeedleAirspeed", "NeedleAltitude", "NeedleAltitudeThousands", "NeedleClimb", "SlipBall",
        "NeedleRpm1", "NeedleRpm2", "NeedleRpm3",
        "NeedleOilTemp1", "NeedleOilTemp2", "NeedleOilTemp3",
        "NeedlePitchTrim", "NeedleRollTrim", "NeedleYawTrim",
    ];
    private static readonly string[] ItalianTrimotorMovingNodes =
    [
        "NeedleAirspeed", "NeedleAltitude", "NeedleAltitudeThousands", "NeedleClimb", "SlipBall",
        "DirectionCard",
        "NeedleRpm1", "NeedleRpm2", "NeedleRpm3",
        "NeedleBoost1", "NeedleBoost2", "NeedleBoost3",
        "NeedleOilTemp1", "NeedleOilTemp2", "NeedleOilTemp3",
        "NeedleFuel", "NeedleFlap",
        "NeedlePitchTrim", "NeedleRollTrim", "NeedleYawTrim",
    ];
    private static readonly string[] PistonQuadMovingNodes =
    [
        "NeedleAirspeed", "NeedleAltitude", "NeedleAltitudeThousands", "NeedleClimb", "SlipBall",
        "DirectionCard",
        "NeedleRpm1", "NeedleRpm2", "NeedleRpm3", "NeedleRpm4",
        "NeedleBoost1", "NeedleBoost2", "NeedleBoost3", "NeedleBoost4",
        "NeedleCoolant1", "NeedleCoolant2", "NeedleCoolant3", "NeedleCoolant4",
        "NeedleOilTemp1", "NeedleOilTemp2", "NeedleOilTemp3", "NeedleOilTemp4",
        "NeedlePitchTrim", "NeedleRollTrim", "NeedleYawTrim",
    ];
    private static readonly string[] UsBomberMovingNodes = [.. PistonQuadMovingNodes, "NeedleFlap"];
    private static readonly string[] TwinUtilityMovingNodes = [.. PistonTwinMovingNodes, "NeedleFuel", "NeedleFlap"];
    private static readonly string[] Fw190FlapNodes = ["FlapRetracted", "FlapTakeoff", "FlapLanding"];
    private static readonly string[] ShadowNodes = ["CabinShadowTub", "CabinShadowPanel", "CabinShadowHeadPlate"];

    private readonly string _aircraftId;
    private readonly Fit _fit;
    private readonly Dictionary<string, Node3D> _moving;
    // Rest orientation of dials authored on a tilted panel (P-51D: 8 deg panel, 42 deg
    // floor fuel gauges). SetAngle spins them about their own face normal instead of
    // replacing the tilt; nodes with an identity rest basis keep the old code path.
    private readonly Dictionary<string, Basis> _tiltedRest = new();
    private readonly ShaderMaterial _horizon;
    private readonly Vector3 _slipCenter;
    private readonly Vector3 _flapNeedleRest;
    private readonly StandardMaterial3D? _gearUp;
    private readonly StandardMaterial3D? _gearDown;
    private readonly StandardMaterial3D[] _flapLamps;
    private readonly StandardMaterial3D? _lowFuelLamp;
    private readonly SpitfireCockpit.CockpitLightingRig _lightingRig;
    private readonly SpitfireCockpit.CanopyWeatherRig _weatherRig;
    private readonly ShaderMaterial[] _canopyGlassMaterials;
    private int _lastCanopyAtmosphereRevision;
    private readonly Node3D? _controlColumn;
    private readonly Node3D? _pedalLeft;
    private readonly Node3D? _pedalRight;
    private readonly Vector3 _pedalLeftRest;
    private readonly Vector3 _pedalRightRest;
    private readonly Node3D? _throttleLever;
    private readonly Node3D? _propLever;
    private readonly Node3D? _mixtureLever;
    private readonly Node3D? _elevatorTrimWheel;
    private readonly Node3D? _rudderTrimWheel;
    private readonly Node3D? _flapLever;
    private readonly Node3D? _gearLever;
    private readonly MeshInstance3D? _ww1OpticalDisc;
    private readonly ShaderMaterial? _ww1OpticalMat;
    private double _untilNextSample;

    private FighterCockpit(string aircraftId, Node3D root, Fit fit, Dictionary<string, Node3D> moving, ShaderMaterial horizon,
        StandardMaterial3D? gearUp, StandardMaterial3D? gearDown, StandardMaterial3D[] flapLamps,
        SpitfireCockpit.CockpitLightingRig lightingRig,
        SpitfireCockpit.CanopyWeatherRig weatherRig,
        ShaderMaterial[] canopyGlassMaterials,
        Node3D? controlColumn = null, Node3D? pedalLeft = null, Node3D? pedalRight = null,
        Node3D? throttleLever = null, Node3D? propLever = null, Node3D? mixtureLever = null,
        Node3D? elevatorTrimWheel = null, Node3D? rudderTrimWheel = null,
        Node3D? flapLever = null, Node3D? gearLever = null,
        MeshInstance3D? ww1OpticalDisc = null, ShaderMaterial? ww1OpticalMat = null)
    {
        _aircraftId = aircraftId;
        Root = root;
        _fit = fit;
        _moving = moving;
        Basis panelTiltFallback = moving.TryGetValue("NeedleOilTemp", out Node3D? refDial)
            ? refDial.Basis
            : Basis.Identity;
        foreach ((string name, Node3D node) in moving)
        {
            // Auxiliary Bf 109 pressure / MW-50 needles are exported with static Z park angles
            // baked into their node rotation; take the clean panel-tilt basis from NeedleOilTemp
            // so 0 deg points straight up (12 o'clock) on the tilted panel.
            Basis rest = name is "NeedlePressureOil" or "NeedlePressureFuel" or "NeedleMW50"
                ? panelTiltFallback
                : node.Basis;
            if (!rest.IsEqualApprox(Basis.Identity))
            {
                _tiltedRest[name] = rest;
            }
        }
        _horizon = horizon;
        _slipCenter = moving["SlipBall"].Position;
        _flapNeedleRest = moving.TryGetValue("NeedleFlap", out Node3D? flapNeedle) ? flapNeedle.Position : Vector3.Zero;
        _gearUp = gearUp;
        _gearDown = gearDown;
        _flapLamps = flapLamps;
        if (fit is Fit.Bf109 or Fit.Bf109K4 or Fit.Ju87 or Fit.Komet && root.FindChild("LowFuelLamp", true, false) is MeshInstance3D lowFuelMesh)
        {
            _lowFuelLamp = CreateLamp(new Color("#d99022"));
            lowFuelMesh.MaterialOverride = _lowFuelLamp;
            lowFuelMesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        }
        _lightingRig = lightingRig;
        _weatherRig = weatherRig;
        _canopyGlassMaterials = canopyGlassMaterials;
        _lastCanopyAtmosphereRevision = World.SkyAtmosphereModel.CurrentRevision;
        _controlColumn = controlColumn;
        _pedalLeft = pedalLeft;
        _pedalRight = pedalRight;
        _pedalLeftRest = pedalLeft?.Position ?? Vector3.Zero;
        _pedalRightRest = pedalRight?.Position ?? Vector3.Zero;
        _throttleLever = throttleLever;
        _propLever = propLever;
        _mixtureLever = mixtureLever;
        _elevatorTrimWheel = elevatorTrimWheel;
        _rudderTrimWheel = rudderTrimWheel;
        _flapLever = flapLever;
        _gearLever = gearLever;
        _ww1OpticalDisc = ww1OpticalDisc;
        _ww1OpticalMat = ww1OpticalMat;
    }

    /// <summary>Updates WW1 hollow optical tube exit-pupil aperture visibility &amp; etched reticle style (Spec 0188).</summary>
    public void ApplyWw1Gunsight(GunsightOption option)
    {
        if (_ww1OpticalDisc is null || !GodotObject.IsInstanceValid(_ww1OpticalDisc))
        {
            return;
        }

        _ww1OpticalDisc.Visible = option.UsesOpticalAperture;
        if (_ww1OpticalMat is not null && option.UsesOpticalAperture)
        {
            _ww1OpticalMat.SetShaderParameter("ww1_tube_style", option.OpticalTubeStyle);
        }
    }

    public Node3D Root { get; }

    public static FighterCockpit? Load(Node3D parent, string aircraftId)
    {
        (Fit fit, string label) = aircraftId switch
        {
            "bf109-f2" => (Fit.Bf109, "Bf 109 F-2"),
            "hurricane-mk2b" => (Fit.Typhoon, "Hurricane Mk IIb"),
            "bf109-g6" => (Fit.Bf109, "Bf 109 G-6"),
            "bf109-k4" => (Fit.Bf109K4, "Bf 109 K-4"),
            "fw190-a8" => (Fit.Fw190, "Fw 190 A-8"),
            "fw190-d9" => (Fit.Fw190D9, "Fw 190 D-9"),
            "p51d-25" => (Fit.Mustang, "P-51D-25"),
            "p47b" => (Fit.Thunderbolt, "P-47B"),
            "p47d-25" => (Fit.Thunderbolt, "P-47D-25"),
            "typhoon-1b" => (Fit.Typhoon, "Typhoon Mk Ib"),
            "me262-a1a" => (Fit.Me262, "Me 262 A-1a"),
            "ho229-v3" => (Fit.Me262, "Horten Ho 229 V3"),
            "me163-b1a" => (Fit.Komet, "Me 163 B-1a Komet"),
            "p38j" => (Fit.Lightning, "P-38J-25"),
            "p39q" => (Fit.Airacobra, "P-39Q-15"),
            "mosquito-fb6" => (Fit.Mosquito, "Mosquito FB VI"),
            "wellington-bx" => (Fit.Wellington, "Wellington B Mk X"),
            "bf110-g4" => (Fit.Bf110, "Bf 110 G-4"),
            "hs129" => (Fit.Bf110, "Henschel Hs 129 B-2"),
            "ar234-b2" => (Fit.Ar234, "Ar 234 B-2"),
            "a20g" => (Fit.Havoc, "A-20G Havoc"),
            "ju87d" => (Fit.Ju87, "Ju 87 D-5 Stuka"),
            "ju88-a4" => (Fit.Ju88, "Ju 88 A-4"),
            "b25j" => (Fit.Mitchell, "B-25J Mitchell"),
            "b26b" => (Fit.Marauder, "B-26B Marauder"),
            "he111-h16" => (Fit.He111, "He 111 H-16"),
            "c47" => (Fit.Skytrain, "C-47A Skytrain"),
            "b17g" => (Fit.Fortress, "B-17G Flying Fortress"),
            "b24j" => (Fit.Liberator, "B-24J Liberator"),
            "lancaster-b1" => (Fit.Lancaster, "Lancaster B.I"),
            "halifax-b3" => (Fit.Halifax, "Halifax B.III"),
            "ju52-3m" => (Fit.TanteJu, "Ju 52/3m"),
            "la5fn" => (Fit.VvsFighter, "Lavochkin La-5FN"),
            "la7" => (Fit.VvsFighter, "Lavochkin La-7"),
            "yak1" => (Fit.VvsFighter, "Yakovlev Yak-1"),
            "yak9" => (Fit.VvsFighter, "Yakovlev Yak-9D"),
            "yak3" => (Fit.VvsFighter, "Yakovlev Yak-3"),
            "i16" => (Fit.VvsFighter, "Polikarpov I-16 Type 24"),
            "il2m3" => (Fit.VvsFighter, "Ilyushin Il-2M3"),
            "po2" => (Fit.VvsFighter, "Polikarpov Po-2"),
            "fokker-dr1" => (Fit.Ww1Scout, "Fokker Dr.I"),
            "albatros-dva" => (Fit.Ww1Scout, "Albatros D.Va"),
            "nieuport-17" => (Fit.Ww1Scout, "Nieuport 17 C.1"),
            "sopwith-triplane" => (Fit.Ww1Scout, "Sopwith Triplane"),
            "sopwith-camel" => (Fit.Ww1Scout, "Sopwith F.1 Camel"),
            "pe2" => (Fit.VvsTwin, "Petlyakov Pe-2FT"),
            "il4" => (Fit.VvsTwin, "Ilyushin Il-4 (DB-3F)"),
            "tu2" => (Fit.VvsTwin, "Tupolev Tu-2S"),
            "a6m2" => (Fit.IjnFighter, "Mitsubishi A6M2 Model 21 Zero"),
            "a6m5" => (Fit.IjnFighter, "Mitsubishi A6M5 Model 52 Zero"),
            "d3a1" => (Fit.IjnFighter, "Aichi D3A1 Model 11 Val"),
            "g4m1" => (Fit.IjnTwin, "Mitsubishi G4M1 Model 11 Betty"),
            "cr42" => (Fit.ItalianFighter, "Fiat CR.42 Falco"),
            "ki43" => (Fit.IjaFighter, "Nakajima Ki-43-II Hayabusa"),
            "mc202" => (Fit.ItalianFighter, "Macchi C.202 Folgore"),
            "sm79" => (Fit.ItalianTrimotor, "Savoia-Marchetti SM.79 Sparviero"),
            "he177" => (Fit.Ju88, "Heinkel He 177 A-5 Greif"),
            _ => throw new ArgumentOutOfRangeException(nameof(aircraftId), aircraftId, "No fighter cockpit fit"),
        };
        string path = $"res://assets/aircraft/{aircraftId}/model/{aircraftId}_cockpit.glb";
        if (ResourceLoader.Load<PackedScene>(path) is not PackedScene packed)
        {
            GD.PushError($"[cockpit] Could not load {path}; retaining legacy panel.");
            return null;
        }

        Node3D root = packed.Instantiate<Node3D>();
        var moving = new Dictionary<string, Node3D>();
        string[] required = fit switch
        {
            Fit.Bf109 or Fit.Bf109K4 or Fit.Ju87 or Fit.Komet => [.. CommonMovingNodes, .. Bf109K4MovingNodes],
            Fit.Mustang => [.. CommonMovingNodes, .. MustangMovingNodes],
            Fit.Airacobra or Fit.Ww1Scout or Fit.IjnFighter or Fit.IjaFighter or Fit.ItalianFighter => [.. CommonMovingNodes, .. Bf109MovingNodes],
            Fit.Thunderbolt => [.. CommonMovingNodes, .. ThunderboltMovingNodes],
            Fit.Typhoon => [.. CommonMovingNodes, .. TyphoonMovingNodes],
            Fit.Me262 or Fit.Ar234 => Me262MovingNodes,
            Fit.Lightning or Fit.Mosquito or Fit.Wellington or Fit.Bf110 or Fit.Ju88 or Fit.He111 or Fit.VvsTwin or Fit.IjnTwin => PistonTwinMovingNodes,
            Fit.Mitchell or Fit.Marauder or Fit.Havoc or Fit.Skytrain => TwinUtilityMovingNodes,
            Fit.TanteJu => PistonTriMovingNodes,
            Fit.ItalianTrimotor => ItalianTrimotorMovingNodes,
            Fit.Fortress or Fit.Liberator => UsBomberMovingNodes,
            Fit.Lancaster or Fit.Halifax => PistonQuadMovingNodes,
            _ => CommonMovingNodes,
        };
        foreach (string name in required)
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
        if (fit == Fit.VvsFighter)
        {
            foreach (string name in VvsOptionalMovingNodes)
            {
                if (!moving.ContainsKey(name) && root.FindChild(name, true, false) is MeshInstance3D optNode)
                {
                    optNode.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                    moving.Add(name, optNode);
                }
            }
        }
        if (fit is Fit.Bf109 or Fit.Bf109K4)
        {
            foreach (string auxName in new[] { "NeedlePressureOil", "NeedlePressureFuel", "NeedleMW50" })
            {
                if (root.FindChild(auxName, true, false) is MeshInstance3D auxNode)
                {
                    auxNode.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
                    moving[auxName] = auxNode;
                }
            }
        }

        MeshInstance3D? Mesh(string name) => root.FindChild(name, true, false) as MeshInstance3D;
        var rearArmour = Mesh("RearArmourPane");
        bool fixedGear = fit is Fit.TanteJu or Fit.Ju87 or Fit.Ww1Scout || aircraftId is "po2" or "d3a1" or "cr42";
        var gearUpMesh = Mesh("GearUp");
        var gearDownLeft = Mesh("GearDownLeft");
        var gearDownRight = Mesh("GearDownRight");
        if (Mesh("HorizonBall") is not { } horizonMesh || Mesh("CockpitStructure") is not { } structure
            || Mesh("HoodPane") is not { } hood || Mesh("ArmourPane") is not { } armour
            || ((fit is Fit.Bf109 or Fit.Bf109K4) && rearArmour is null) || Mesh("ReflectorPane") is not { } reflector
            || Mesh("GaugeGlazing") is not { } gauges
            || (!fixedGear && (gearUpMesh is null || gearDownLeft is null || gearDownRight is null)))
        {
            GD.PushError($"[cockpit] {path} is missing a glazing, indicator or panel mesh; retaining legacy panel.");
            root.Free();
            return null;
        }

        var horizon = new ShaderMaterial { Shader = GD.Load<Shader>("res://assets/shaders/cockpit_horizon.gdshader") };
        horizonMesh.MaterialOverride = horizon;
        horizonMesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        Shader passiveGlass = GD.Load<Shader>("res://assets/shaders/cockpit_passive_glass.gdshader");
        // Exterior-facing canopy glazing only (GaugeGlazing, ReflectorPane, RearArmourPane stay strictly dry).
        ShaderMaterial hoodMat = SetPassiveGlazing(hood, passiveGlass, 0.012f, 0, glassMode: 0);
        ShaderMaterial armourMat = SetPassiveGlazing(armour, passiveGlass, 0.022f, 1, glassMode: 1);
        var weatherGlassList = new List<ShaderMaterial>(3) { hoodMat, armourMat };
        var canopyGlassList = new List<ShaderMaterial>(6) { hoodMat, armourMat };
        if (Mesh("ArmourEdge") is { } armourEdge)
        {
            canopyGlassList.Add(SetPassiveGlazing(armourEdge, passiveGlass, 0.11f, 1, glassMode: 1));
        }
        if (rearArmour is not null)
        {
            canopyGlassList.Add(SetPassiveGlazing(rearArmour, passiveGlass, 0.024f, 1, glassMode: 1));
        }
        canopyGlassList.Add(SetPassiveGlazing(gauges, passiveGlass, 0.009f, 1, glassMode: 2));
        MeshInstance3D? ww1OpticalDisc = null;
        ShaderMaterial? ww1OpticalMat = null;
        if (fit == Fit.Ww1Scout)
        {
            // Spec 0188: Hollow WW1 optical tube reticle disc (Aldis / Oigee / Chretien),
            // shown only when an optical tube sight is selected and hidden for iron sights.
            SpitfireCockpit.SetGlass(reflector, 0.045f, true, 2, gyroPattern: false);
            ww1OpticalDisc = reflector;
            if (reflector.MaterialOverride is ShaderMaterial reflMat)
            {
                ww1OpticalMat = reflMat;
                canopyGlassList.Add(reflMat);
                weatherGlassList.Add(reflMat);
            }

            if (AircraftGunsightModel.TryResolve(aircraftId, null, out GunsightOption defSight))
            {
                reflector.Visible = defSight.UsesOpticalAperture;
                ww1OpticalMat?.SetShaderParameter("ww1_tube_style", defSight.OpticalTubeStyle);
            }
            else
            {
                reflector.Visible = false;
            }
        }
        else if (fit is Fit.Ar234 or Fit.He111 or Fit.Skytrain or Fit.Fortress or Fit.Liberator or Fit.Lancaster or Fit.Halifax or Fit.Wellington or Fit.TanteJu or Fit.IjnTwin
            || aircraftId is "il4" or "po2" or "he177")
        {
            // Unarmed transport / heavy or glazed-nose bomber without forward fixed guns: keep eye-line reference quad hidden at runtime.
            reflector.Visible = false;
        }
        else
        {
            SpitfireCockpit.SetGlass(
                reflector, 0.045f, true, 2,
                gyroPattern: FighterCockpitMotionModel.HasGyroGunsight(aircraftId));
            if (reflector.MaterialOverride is ShaderMaterial reflMat)
            {
                canopyGlassList.Add(reflMat);
            }
        }
        if (Mesh("QuarterPanes") is { } quarter)
        {
            ShaderMaterial quarterMat = SetPassiveGlazing(quarter, passiveGlass, 0.012f, 0, glassMode: 0);
            weatherGlassList.Add(quarterMat);
            canopyGlassList.Add(quarterMat);
        }
        if (fit == Fit.Mustang)
        {
            SetMustangShowcaseFinishes(structure);
        }
        else
        {
            SpitfireCockpit.SetFinishes(structure, microNormal: true);
        }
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
        if (Mesh("CabinShadowCanopy") is { } canopyShadow)
        {
            canopyShadow.CastShadow = GeometryInstance3D.ShadowCastingSetting.ShadowsOnly;
        }
        structure.CastShadow = GeometryInstance3D.ShadowCastingSetting.On;
        (float eyeX, float eyeY, float eyeZ) = SpitfireCockpitMotionModel.GetHeroPilotEyeDatum(aircraftId);
        Vector3 eyePos = new(eyeX, eyeY, eyeZ);
        SpitfireCockpit.CockpitLightingRig lightingRig =
            SpitfireCockpit.AddSkyBounce(root, hood, armour, reflector, floodPosition: null, aircraftId: aircraftId, eyePosition: eyePos);

        StandardMaterial3D? gearUp = null;
        if (gearUpMesh is not null)
        {
            gearUp = CreateLamp(new Color("#b92b20"));
            gearUpMesh.MaterialOverride = gearUp;
        }
        StandardMaterial3D? gearDown = null;
        if (gearDownLeft is not null || gearDownRight is not null)
        {
            gearDown = CreateLamp(new Color("#3d995c"));
            if (gearDownLeft is not null)
            {
                gearDownLeft.MaterialOverride = gearDown;
            }
            if (gearDownRight is not null)
            {
                gearDownRight.MaterialOverride = gearDown;
            }
        }
        StandardMaterial3D[] flapLamps = fit is Fit.Fw190 or Fit.Fw190D9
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
        GD.Print($"[cockpit] {label} 3D panel active");
        var weatherRig = new SpitfireCockpit.CanopyWeatherRig(
            weatherGlassList.ToArray(), eyePos, updatePassiveLightColor: true, cockpitRoot: root);
        MeshInstance3D? BindOptionalControl(string name)
        {
            if (Mesh(name) is not { } node)
            {
                return null;
            }
            node.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
            if (fit == Fit.Mustang)
            {
                SetMustangShowcaseFinishes(node);
            }
            else
            {
                SpitfireCockpit.SetFinishes(node, microNormal: true);
            }
            return node;
        }
        return new FighterCockpit(
            aircraftId, root, fit, moving, horizon, gearUp, gearDown, flapLamps, lightingRig, weatherRig,
            canopyGlassList.ToArray(),
            BindOptionalControl("ControlColumn"),
            BindOptionalControl("RudderPedalLeft"),
            BindOptionalControl("RudderPedalRight"),
            BindOptionalControl("ThrottleLever"),
            BindOptionalControl("PropLever"),
            BindOptionalControl("MixtureLever"),
            BindOptionalControl("ElevatorTrimWheel"),
            BindOptionalControl("RudderTrimWheel"),
            BindOptionalControl("FlapLever"),
            BindOptionalControl("GearLever"),
            ww1OpticalDisc,
            ww1OpticalMat);
    }

    /// <summary>Showcase-only physically-based cockpit finishes for P-51D-25 Mustang.
    /// Leaves all other aircraft completely unchanged.</summary>
    private static void SetMustangShowcaseFinishes(MeshInstance3D meshInstance)
    {
        Shader shader = GD.Load<Shader>("res://assets/shaders/spitfire_cockpit_finish.gdshader");
        for (int i = 0; i < meshInstance.Mesh.GetSurfaceCount(); i++)
        {
            var finish = meshInstance.Mesh.SurfaceGetMaterial(i)?.ResourceName.ToString() switch
            {
                // (paint, wear, roughness, metalness, wrinkle, grainScale, wearAmount, grimeStrength, weave, brushed)
                "CockpitCrackle" => (new Color("#242624"), new Color("#90948c"), 0.58f, 0.08f, 0.48f, 640.0f, 0.22f, 0.28f, 0.0f, 0.0f),
                "CockpitBlind" => (new Color("#1b1d1b"), new Color("#848880"), 0.64f, 0.06f, 0.50f, 680.0f, 0.20f, 0.24f, 0.0f, 0.0f),
                // Authentic USAAF Interior Green (FS 34151)
                "CockpitPaint" => (new Color("#55683f"), new Color("#aeb4a0"), 0.56f, 0.12f, 0.16f, 420.0f, 0.34f, 0.44f, 0.0f, 0.0f),
                "CockpitFrame" => (new Color("#4a5c36"), new Color("#bcc2ae"), 0.38f, 0.24f, 0.10f, 440.0f, 0.52f, 0.42f, 0.0f, 0.0f),
                "CockpitFrameFlange" => (new Color("#384629"), new Color("#aeb4a0"), 0.36f, 0.28f, 0.10f, 460.0f, 0.50f, 0.50f, 0.0f, 0.0f),
                // Windscreen and hood frames, crash bar, well under the windscreen, head armour
                "CockpitFrameBlack" => (new Color("#1e1f1e"), new Color("#7c7f7a"), 0.54f, 0.10f, 0.14f, 460.0f, 0.20f, 0.30f, 0.0f, 0.0f),
                // ANA 613 Olive Drab forward anti-glare cowling & Alclad 24S-T fuselage shoulders
                "CockpitOliveDrab" => (new Color("#44482e"), new Color("#8c9078"), 0.78f, 0.04f, 0.18f, 400.0f, 0.28f, 0.36f, 0.0f, 0.0f),
                "CockpitFloorPlywood" => (new Color("#1a1917"), new Color("#484238"), 0.78f, 0.02f, 0.24f, 520.0f, 0.32f, 0.56f, 0.0f, 0.0f),
                "CockpitAlclad" => (new Color("#babfc4"), new Color("#dde2e6"), 0.28f, 0.84f, 0.06f, 420.0f, 0.24f, 0.20f, 0.0f, 0.68f),
                "CockpitBakelite" => (new Color("#26221e"), new Color("#564a3e"), 0.36f, 0.02f, 0.14f, 520.0f, 0.20f, 0.34f, 0.0f, 0.0f),
                "CockpitBakeliteBrown" => (new Color("#4a2d1e"), new Color("#725440"), 0.38f, 0.03f, 0.12f, 520.0f, 0.18f, 0.32f, 0.0f, 0.0f),
                "CockpitAlloy" => (new Color("#a6aca4"), new Color("#d6dad4"), 0.34f, 0.78f, 0.08f, 440.0f, 0.50f, 0.40f, 0.0f, 0.82f),
                // Polished hood rail: little wear contrast, or it reads as galvanised sheet
                "CockpitRailAlloy" => (new Color("#aeb2af"), new Color("#c4c8c5"), 0.30f, 0.82f, 0.04f, 440.0f, 0.12f, 0.10f, 0.0f, 0.70f),
                "CockpitResin" => (new Color("#4c5c38"), new Color("#9ca48a"), 0.48f, 0.20f, 0.16f, 400.0f, 0.36f, 0.40f, 0.0f, 0.0f),
                "CockpitLeather" => (new Color("#241c17"), new Color("#4c3e32"), 0.68f, 0.00f, 0.38f, 540.0f, 0.22f, 0.34f, 0.0f, 0.0f),
                "CockpitWebbing" => (new Color("#9a8862"), new Color("#cab88e"), 0.84f, 0.00f, 0.22f, 480.0f, 0.10f, 0.30f, 0.65f, 0.0f),
                "CockpitSteel" => (new Color("#727670"), new Color("#c2c6c0"), 0.40f, 0.74f, 0.10f, 460.0f, 0.58f, 0.60f, 0.0f, 0.80f),
                "CockpitFasteners" => (new Color("#80847c"), new Color("#ccd0c8"), 0.42f, 0.66f, 0.12f, 480.0f, 0.64f, 0.62f, 0.0f, 0.85f),
                "CockpitBrass" => (new Color("#966c38"), new Color("#d6ac66"), 0.38f, 0.78f, 0.08f, 420.0f, 0.40f, 0.50f, 0.0f, 0.55f),
                "CockpitRubber" => (new Color("#222422"), new Color("#484640"), 0.82f, 0.00f, 0.32f, 620.0f, 0.18f, 0.54f, 0.0f, 0.0f),
                "CockpitRed" => (new Color("#9c2418"), new Color("#c8785e"), 0.36f, 0.04f, 0.14f, 480.0f, 0.22f, 0.34f, 0.0f, 0.0f),
                "CockpitYellow" => (new Color("#b88218"), new Color("#e2b64e"), 0.42f, 0.04f, 0.14f, 480.0f, 0.20f, 0.32f, 0.0f, 0.0f),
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
            meshInstance.SetSurfaceOverrideMaterial(i, material);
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

    internal static ShaderMaterial SetPassiveGlazing(
        MeshInstance3D mesh, Shader shader, float opacity, int priority, int glassMode = 0)
    {
        var material = new ShaderMaterial { Shader = shader, RenderPriority = priority };
        material.SetShaderParameter("glass_mode", glassMode);
        material.SetShaderParameter("opacity", opacity);
        if (glassMode == 1)
        {
            material.SetShaderParameter("fresnel_gain", 0.32f);
            material.SetShaderParameter("env_refl_strength", 0.38f);
            material.SetShaderParameter("glass_roughness", 0.026f);
            material.SetShaderParameter("edge_strength", 0.28f);
            material.SetShaderParameter("grime_strength", 0.010f);
            material.SetShaderParameter("scratch_strength", 0.04f);
        }
        else if (glassMode == 2)
        {
            material.SetShaderParameter("fresnel_gain", 0.20f);
            material.SetShaderParameter("env_refl_strength", 0.26f);
            material.SetShaderParameter("glass_roughness", 0.022f);
            material.SetShaderParameter("edge_strength", 0.0f);
            material.SetShaderParameter("grime_strength", 0.0f);
            material.SetShaderParameter("scratch_strength", 0.0f);
        }
        else
        {
            material.SetShaderParameter("fresnel_gain", 0.28f);
            material.SetShaderParameter("env_refl_strength", 0.36f);
            material.SetShaderParameter("glass_roughness", 0.036f);
            material.SetShaderParameter("edge_strength", 0.0f);
            material.SetShaderParameter("grime_strength", 0.014f);
            material.SetShaderParameter("scratch_strength", 0.14f);
        }
        World.SkyAtmosphereApplier.ApplyToCanopyMaterial(material);
        mesh.MaterialOverride = material;
        mesh.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        return material;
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

    public void UpdateShowcaseIndicators(double gearPosition, double flapPosition)
    {
        if (_gearUp is not null)
        {
            _gearUp.EmissionEnergyMultiplier = gearPosition <= 0.005 ? LampLitEmissionEnergy : 0.0f;
        }
        if (_gearDown is not null)
        {
            _gearDown.EmissionEnergyMultiplier = gearPosition >= 0.995 ? LampLitEmissionEnergy : 0.0f;
        }
        if (_fit is Fit.Fw190 or Fit.Fw190D9 && _flapLamps.Length >= 3)
        {
            FighterCockpitMotionModel.Fw190FlapLampState lamps =
                FighterCockpitMotionModel.ComputeFw190FlapLamps(flapPosition);
            _flapLamps[0].EmissionEnergyMultiplier = lamps.RetractedLit ? LampLitEmissionEnergy : 0.0f;
            _flapLamps[1].EmissionEnergyMultiplier = lamps.TakeoffLit ? LampLitEmissionEnergy : 0.0f;
            _flapLamps[2].EmissionEnergyMultiplier = lamps.LandingLit ? LampLitEmissionEnergy : 0.0f;
        }
    }

    public void UpdateShowcaseIndicators(
        double elevator,
        double aileron,
        double rudder,
        double throttle,
        double rpm,
        double flapPosition,
        double gearPosition)
    {
        UpdateShowcaseIndicators(gearPosition, flapPosition);
        ApplyMovableControls(
            elevator: elevator,
            aileron: aileron,
            rudder: rudder,
            throttle: throttle,
            engineRpm: rpm,
            idleRpm: 600.0,
            maxRpm: 3000.0,
            mixture: 1.0,
            trimElevator: 0.0,
            trimRudder: 0.0,
            flapPosition: flapPosition,
            gearPosition: gearPosition);
    }

    public void UpdateFrom(AircraftSimulator sim, double delta, Controls controls, double? trueHeadingDegrees)
    {
        // Avoid resending instrument transforms to the renderer on every uncapped frame.
        _untilNextSample -= delta;
        if (_untilNextSample > 0)
        {
            return;
        }
        _untilNextSample = Math.Max(0, _untilNextSample + 1.0 / 120.0);
        _lightingRig.Update(World.SkyAtmosphereModel.Current.SunElevationDegrees);
        SyncCanopyGlassAtmosphere();
        _weatherRig.Update(sim);
        UpdateMovableControls(sim, controls);
        if ((sim.AirframeDamage.EquipmentFailures & EquipmentFailureFlags.Instruments) != 0)
        {
            return;
        }

        bool us = _fit is Fit.Mustang or Fit.Thunderbolt or Fit.Lightning or Fit.Airacobra or Fit.Havoc or Fit.Mitchell or Fit.Marauder or Fit.Skytrain or Fit.Fortress or Fit.Liberator;
        bool ww1Imperial = _fit == Fit.Ww1Scout && _aircraftId is "sopwith-triplane" or "sopwith-camel";
        bool typhoon = _fit == Fit.Typhoon;
        bool fw190 = _fit is Fit.Fw190 or Fit.Fw190D9;
        double ias = Math.Sqrt(2.0 * sim.Telemetry.DynamicPressurePa / Isa.SeaLevelDensityKgM3);
        SetAngle("NeedleAirspeed", _fit switch
        {
            Fit.Ww1Scout => ww1Imperial
                ? Linear(ias * 2.23693629, 0, 160, -140, 140)
                : Linear(ias * 3.6, 0, 260, -140, 140),
            Fit.Mustang or Fit.Thunderbolt or Fit.Lightning or Fit.Airacobra => Linear(ias * 2.23693629, 0, 600, -144, 144),
            Fit.Havoc => Linear(ias * 2.23693629, 0, 450, -144, 144),
            Fit.Mitchell or Fit.Marauder => Linear(ias * 2.23693629, 0, 400, -144, 144),
            Fit.Skytrain => Linear(ias * 2.23693629, 0, 300, -144, 144),
            Fit.Fortress or Fit.Liberator => Linear(ias * 2.23693629, 0, 350, -144, 144),
            Fit.Typhoon or Fit.Lancaster or Fit.Halifax or Fit.Wellington => Interpolate(ias * 2.23693629, RafSpeedMarks, RafSpeedAngles),
            Fit.Mosquito => Interpolate(ias * 1.94384449, RafSpeedMarks, RafSpeedAngles),
            Fit.Fw190 or Fit.Fw190D9 => Linear(ias * 3.6, 0, 900, 0, 432),
            Fit.Me262 or Fit.Komet => Linear(ias * 3.6, 0, 1000, -150, 150),
            Fit.Ar234 => Linear(ias * 3.6, 0, 900, -150, 150),
            Fit.Bf109K4 => Interpolate(ias * 3.6, K4SpeedMarks, K4SpeedAngles),
            Fit.He111 => Interpolate(ias * 3.6, He111SpeedMarks, He111SpeedAngles),
            Fit.TanteJu => Interpolate(ias * 3.6, Ju52SpeedMarks, Ju52SpeedAngles),
            Fit.VvsFighter => _aircraftId == "la5fn"
                ? Interpolate(ias * 3.6, SpeedMarks, SpeedAngles)
                : Interpolate(ias * 3.6, VvsSpeedMarks, VvsSpeedAngles),
            Fit.IjnFighter or Fit.IjnTwin => Linear(ias * 1.94384449, 0, 350, -144, 144),
            Fit.IjaFighter => Linear(ias * 3.6, 0, 700, -144, 144),
            Fit.ItalianFighter => Linear(ias * 3.6, 0, 800, -144, 144),
            Fit.ItalianTrimotor => Linear(ias * 3.6, 0, 550, -144, 144),
            _ => Interpolate(ias * 3.6, SpeedMarks, SpeedAngles),
        });
        const double FeetPerMetre = 3.280839895;
        double altitude = sim.State.AltitudeMeters * (us || ww1Imperial || typhoon || _fit is Fit.Mosquito or Fit.Lancaster or Fit.Halifax or Fit.Wellington ? FeetPerMetre : 1.0);
        SetAngle("NeedleAltitude", (float)(altitude % 1000 / 1000 * 360));
        double altThousandsFullScale = _fit == Fit.Komet ? 15000.0 : 10000.0;
        SetAngle("NeedleAltitudeThousands", (float)(altitude % altThousandsFullScale / altThousandsFullScale * 360));
        double fpm = sim.State.VelocityEnu.Z * FeetPerMetre * 60;
        SetAngle("NeedleClimb", _fit switch
        {
            Fit.Ww1Scout => ww1Imperial
                ? Interpolate(fpm, UsClimbMarks, ClimbAngles)
                : Interpolate(sim.State.VelocityEnu.Z, ClimbMarks, ClimbAngles),
            Fit.Mustang or Fit.Thunderbolt or Fit.Lightning or Fit.Airacobra or Fit.Mosquito or Fit.Wellington or Fit.Havoc or Fit.Mitchell or Fit.Marauder or Fit.Skytrain or Fit.Fortress or Fit.Liberator or Fit.Lancaster or Fit.Halifax => Interpolate(fpm, UsClimbMarks, ClimbAngles),
            Fit.Typhoon => Linear(fpm, -3000, 3000),
            Fit.Komet => Interpolate(sim.State.VelocityEnu.Z, KometClimbMarks, ClimbAngles),
            Fit.Ju88 or Fit.He111 or Fit.IjnTwin => Interpolate(sim.State.VelocityEnu.Z, Ju88ClimbMarks, ClimbAngles),
            _ => Interpolate(sim.State.VelocityEnu.Z, ClimbMarks, ClimbAngles),
        });

        Basis basis = SimBridge.ToGodot(sim.State.Orientation);
        float heading = (float?)trueHeadingDegrees ?? Mathf.RadToDeg(Mathf.Atan2(-basis.Z.X, basis.Z.Z));
        if (_moving.ContainsKey("DirectionCard"))
        {
            SetAngle("DirectionCard", -heading);
        }
        float pitch = Mathf.Asin(Mathf.Clamp(-basis.Z.Y, -1, 1));
        float roll = Mathf.Atan2(-basis.X.Y, basis.Y.Y);
        _horizon.SetShaderParameter(HorizonPitchParam, Mathf.Clamp(pitch * 1.35f, -0.8f, 0.8f));
        _horizon.SetShaderParameter(HorizonRollParam, roll);
        float slip = (float)Math.Clamp(sim.Telemetry.BetaRad / 0.14, -1.0, 1.0);
        _moving["SlipBall"].Position = _slipCenter + new Vector3(slip * 0.014f, slip * slip * 0.003f, 0);

        if (_gearUp is not null)
        {
            _gearUp.EmissionEnergyMultiplier = sim.GearPosition <= 0.005 ? LampLitEmissionEnergy : 0.0f;
        }
        if (_gearDown is not null)
        {
            _gearDown.EmissionEnergyMultiplier = sim.GearPosition >= 0.995 ? LampLitEmissionEnergy : 0.0f;
        }
        if (_fit == Fit.Ar234)
        {
            // Jumo 004B tachometers: high range 3000-15000 rpm on the main scale (low range 400-2000 rpm).
            SetAngle("NeedleRpmLeft", Linear(sim.EngineRpmAt(0), 3000, 15000));
            SetAngle("NeedleRpmRight", Linear(sim.EngineRpmAt(1), 3000, 15000));
            if (sim.EngineExhaustGasTempAt(0) is double left)
            {
                SetAngle("NeedleGasTempLeft", Linear(left, 300, 900));
            }
            if (sim.EngineExhaustGasTempAt(1) is double right)
            {
                SetAngle("NeedleGasTempRight", Linear(right, 300, 900));
            }
            float fractionAngle = Linear(sim.State.FuelKg / sim.Definition.FuelMassKg, 0, 1);
            SetAngle("NeedleFuelFront", fractionAngle);
            SetAngle("NeedleFuelRear", fractionAngle);
            SetAngle("NeedleStabiliser", Linear(controls.TrimElevator, -1, 1, -65, 65));
            SetAngle("NeedleRudderTrim", Linear(controls.TrimRudder, -1, 1, -65, 65));
            return;
        }

        if (_fit == Fit.Me262)
        {
            // Jumo 004B tachometers: high range 3000-15000 rpm on the main scale (low range 400-2000 rpm).
            SetAngle("NeedleRpmLeft", Linear(sim.EngineRpmAt(0), 3000, 15000));
            SetAngle("NeedleRpmRight", Linear(sim.EngineRpmAt(1), 3000, 15000));
            if (sim.EngineExhaustGasTempAt(0) is double left)
            {
                SetAngle("NeedleGasTempLeft", Linear(left, 300, 900));
            }
            if (sim.EngineExhaustGasTempAt(1) is double right)
            {
                SetAngle("NeedleGasTempRight", Linear(right, 300, 900));
            }
            // Only total fuel is simulated. Both historical faces are labelled
            // as estimates and show the same fraction, not separate tank levels.
            float fractionAngle = Linear(sim.State.FuelKg / sim.Definition.FuelMassKg, 0, 1);
            SetAngle("NeedleFuelFront", fractionAngle);
            SetAngle("NeedleFuelRear", fractionAngle);
            SetAngle("NeedleStabiliser", Linear(controls.TrimElevator, -1, 1, -65, 65));
            SetAngle("NeedleRudderTrim", Linear(controls.TrimRudder, -1, 1, -65, 65));
            return;
        }

        if (_fit is Fit.Lightning or Fit.Mosquito or Fit.Wellington or Fit.Bf110 or Fit.Havoc or Fit.Ju88 or Fit.Mitchell or Fit.Marauder or Fit.He111 or Fit.Skytrain or Fit.VvsTwin or Fit.IjnTwin)
        {
            UpdatePistonEngine(sim, 0, "Left");
            UpdatePistonEngine(sim, 1, "Right");
            SetAngle("NeedlePitchTrim", Linear(controls.TrimElevator, -1, 1, -65, 65));
            SetAngle("NeedleRollTrim", Linear(controls.TrimAileron, -1, 1, -65, 65));
            SetAngle("NeedleYawTrim", Linear(controls.TrimRudder, -1, 1, -65, 65));
            if (_fit is Fit.Mitchell or Fit.Marauder or Fit.Havoc or Fit.Skytrain)
            {
                SetAngle("NeedleFlap", Linear(sim.FlapPosition, 0, 1));
                SetAngle("NeedleFuel", Linear(sim.State.FuelKg / sim.Definition.FuelMassKg, 0, 1));
            }
            return;
        }

        if (_fit is Fit.TanteJu or Fit.ItalianTrimotor)
        {
            UpdatePistonEngine(sim, 0, "1");
            UpdatePistonEngine(sim, 1, "2");
            UpdatePistonEngine(sim, 2, "3");
            SetAngle("NeedlePitchTrim", Linear(controls.TrimElevator, -1, 1, -65, 65));
            SetAngle("NeedleRollTrim", Linear(controls.TrimAileron, -1, 1, -65, 65));
            SetAngle("NeedleYawTrim", Linear(controls.TrimRudder, -1, 1, -65, 65));
            if (_fit == Fit.ItalianTrimotor)
            {
                SetAngle("NeedleFlap", Linear(sim.FlapPosition, 0, 1));
                SetAngle("NeedleFuel", Linear(sim.State.FuelKg / Math.Max(1.0, sim.Definition.FuelMassKg), 0, 1));
            }
            return;
        }

        if (_fit is Fit.Fortress or Fit.Liberator or Fit.Lancaster or Fit.Halifax)
        {
            UpdatePistonEngine(sim, 0, "1");
            UpdatePistonEngine(sim, 1, "2");
            UpdatePistonEngine(sim, 2, "3");
            UpdatePistonEngine(sim, 3, "4");
            SetAngle("NeedlePitchTrim", Linear(controls.TrimElevator, -1, 1, -65, 65));
            SetAngle("NeedleRollTrim", Linear(controls.TrimAileron, -1, 1, -65, 65));
            SetAngle("NeedleYawTrim", Linear(controls.TrimRudder, -1, 1, -65, 65));
            if (_fit is Fit.Fortress or Fit.Liberator)
            {
                SetAngle("NeedleFlap", Linear(sim.FlapPosition, 0, 1));
            }
            return;
        }

        if (_fit == Fit.Komet)
        {
            // Walter HWK 109-509A-2 liquid-rocket instrumentation:
            // SCHUB 0..100% thrust, DRUCK 0..30 atü combustion chamber pressure (~24 atü full),
            // T-STOFF / C-STOFF 0..120 °C, VORRAT 0..2010 kg combined propellant + LowFuelLamp.
            double maxRpm = sim.Definition.EngineUnits.Length > 0
                ? Math.Max(1.0, sim.Definition.EngineUnits[0].MaxRpm)
                : 10000.0;
            double thrustFrac = Math.Clamp(sim.EngineRpm / maxRpm, 0.0, 1.0);
            SetAngle("NeedleRpm", Linear(thrustFrac * 100.0, 0.0, 100.0));
            SetAngle("NeedleBoost", Linear(thrustFrac * 24.0, 0.0, 30.0));
            SetAngle("NeedleCoolant", Linear(sim.CoolantC, 0.0, 120.0));
            SetAngle("NeedleOilTemp", Linear(sim.OilC, 0.0, 120.0));
            SetAngle("NeedleFuel", Linear(sim.State.FuelKg, 0.0, 2010.0));
            if (_lowFuelLamp is not null)
            {
                _lowFuelLamp.EmissionEnergyMultiplier = sim.State.FuelKg <= sim.Definition.FuelMassKg * 0.10
                    ? LampLitEmissionEnergy : 0.0f;
            }
            return;
        }

        bool isRocket = sim.Definition.EngineUnits.Length > 0 && sim.Definition.EngineUnits[0].IsRocket;
        SetAngle("NeedleRpm", isRocket
            ? Linear(sim.EngineRpm, 0.0, Math.Max(1.0, sim.Definition.EngineUnits[0].MaxRpm))
            : Linear(sim.EngineRpm, us || typhoon || _fit is Fit.VvsFighter or Fit.Ww1Scout or Fit.IjnFighter or Fit.IjaFighter or Fit.ItalianFighter ? 0 : 500, _fit switch
            {
                Fit.Ww1Scout => 2000,
                Fit.Fw190 or Fit.IjnFighter or Fit.IjaFighter or Fit.ItalianFighter => 3000,
                Fit.Fw190D9 => 3500,
                Fit.Thunderbolt => 4500,
                Fit.Typhoon => 4000,
                Fit.VvsFighter => _aircraftId == "la5fn" ? 3000 : 3500,
                _ => 3500,
            }));
        // ata is absolute technical atmospheres (1 kgf/cm²); VVS MV-12/16 gauges read mmHg (1 inHg = 25.4 mmHg).
        SetAngle("NeedleBoost", _fit switch
        {
            Fit.Ww1Scout => Linear(sim.ManifoldPressureInHg * (3386.389 / 98066.5), 0.2, 1.2),
            Fit.Mustang or Fit.Thunderbolt or Fit.Airacobra => Linear(sim.ManifoldPressureInHg, 10, 80),
            Fit.Typhoon => Linear((sim.ManifoldPressureInHg - 29.92126) * 0.491154, -4, 20),
            Fit.Fw190D9 => Linear(sim.ManifoldPressureInHg * (3386.389 / 98066.5), 0.5, 2.5),
            Fit.Bf109K4 => Interpolate(sim.ManifoldPressureInHg * (3386.389 / 98066.5), K4BoostMarks, K4BoostAngles),
            Fit.VvsFighter => Linear(sim.ManifoldPressureInHg * 25.4, 300.0, _aircraftId == "la5fn" ? 1200.0 : 1600.0),
            Fit.IjnFighter or Fit.IjaFighter => Linear((sim.ManifoldPressureInHg - 29.92126) * 25.4, -400.0, 400.0),
            _ => Linear(sim.ManifoldPressureInHg * (3386.389 / 98066.5), 0.6, 1.8),
        });
        SetAngle("NeedleOilTemp", Linear(sim.OilC, 0, fw190 ? 130 : 120));
        float fuelAngle = Linear(sim.State.FuelKg / sim.Definition.FuelMassKg, 0, 1);
        SetAngle("NeedleFuel", fuelAngle);
        if (_lowFuelLamp is not null)
        {
            // K-4 Part 9A §II.9: lamp warns at roughly 10 minutes remaining; proxy from fuel fraction.
            _lowFuelLamp.EmissionEnergyMultiplier = sim.State.FuelKg <= sim.Definition.FuelMassKg * 0.10
                ? LampLitEmissionEnergy : 0.0f;
        }
        if (_fit == Fit.Mustang)
        {
            SetAngle("NeedleFuelRight", fuelAngle);
        }
        else if (typhoon)
        {
            // AP 1804A vertical linear flap strip: slide horizontal pointer vertically along -Y.
            _moving["NeedleFlap"].Position = _flapNeedleRest
                + new Vector3(0.0f, -(float)Math.Clamp(sim.FlapPosition, 0.0, 1.0) * 0.044f, 0.0f);
            SetAngle("NeedleCoolant", Linear(sim.CoolantC, 0, 150));
        }
        if (fw190)
        {
            FighterCockpitMotionModel.Fw190FlapLampState lamps =
                FighterCockpitMotionModel.ComputeFw190FlapLamps(sim.FlapPosition);
            _flapLamps[0].EmissionEnergyMultiplier = lamps.RetractedLit ? LampLitEmissionEnergy : 0.0f;
            _flapLamps[1].EmissionEnergyMultiplier = lamps.TakeoffLit ? LampLitEmissionEnergy : 0.0f;
            _flapLamps[2].EmissionEnergyMultiplier = lamps.LandingLit ? LampLitEmissionEnergy : 0.0f;
        }
        else
        {
            if (_moving.ContainsKey("CompassCard"))
            {
                SetAngle("CompassCard", -heading);
            }
            if (_moving.ContainsKey("NeedleTurn"))
            {
                SetAngle("NeedleTurn", Linear(sim.State.AngularVelocityBody.Z, -0.10472, 0.10472, -45, 45));
            }
            if (_fit is Fit.Bf109 or Fit.Bf109K4 or Fit.Ju87 or Fit.Mustang or Fit.Airacobra)
            {
                SetAngle("NeedleCoolant", Linear(sim.CoolantC, us ? 0 : 40, 140));
            }
            else if (_fit is Fit.VvsFighter or Fit.IjnFighter or Fit.IjaFighter && _moving.ContainsKey("NeedleCoolant"))
            {
                // Air-cooled radial (ASh-82FN, Sakae 12, Ha-115) reads 0..300 °C CHT; liquid-cooled reads 0..120 °C.
                SetAngle("NeedleCoolant", Linear(sim.CoolantC, 0.0, sim.Definition.CoolantMaxC > 140.0 ? 300.0 : 120.0));
            }
            else if (_fit == Fit.ItalianFighter && _moving.ContainsKey("NeedleCoolant"))
            {
                // Air-cooled radial (Fiat A.74) reads 0..300 °C CHT; liquid glycol (RA.1000) reads 0..130 °C.
                SetAngle("NeedleCoolant", Linear(sim.CoolantC, 0.0, sim.Definition.CoolantMaxC > 140.0 ? 300.0 : 130.0));
            }
            else if (_fit == Fit.Ww1Scout && _moving.ContainsKey("NeedleCoolant"))
            {
                // WW1 rotary air-cooled reads 0..250 °C CHT; liquid-cooled inline (Mercedes D.IIIaü) reads 0..120 °C water.
                SetAngle("NeedleCoolant", Linear(sim.CoolantC, 0.0, sim.Definition.CoolantMaxC > 140.0 ? 250.0 : 120.0));
            }
            if (_fit is Fit.Bf109 or Fit.Bf109K4)
            {
                FighterCockpitMotionModel.Bf109PressureReadings press =
                    FighterCockpitMotionModel.ComputeBf109Pressures(
                        sim.EngineRpm, sim.Definition.IdleRpm, sim.Definition.MaxRpm,
                        sim.OilC, sim.ManifoldPressureInHg, sim.State.FuelKg,
                        sim.EngineOilPressurePsiAt(0));
                if (_moving.ContainsKey("NeedlePressureOil"))
                {
                    SetAngle("NeedlePressureOil", Linear(press.OilPressureKgCm2, 0.0, 12.0));
                }
                if (_moving.ContainsKey("NeedlePressureFuel"))
                {
                    SetAngle("NeedlePressureFuel", Linear(press.FuelPressureKgCm2, 0.0, 12.0));
                }
                if (_moving.ContainsKey("NeedleMW50"))
                {
                    SetAngle("NeedleMW50", Linear(press.Mw50PressureKgCm2, 0.0, 1.5));
                }
            }
        }
    }

    private void UpdateMovableControls(AircraftSimulator sim, Controls controls) =>
        ApplyMovableControls(
            elevator: controls.Elevator,
            aileron: controls.Aileron,
            rudder: controls.Rudder,
            throttle: controls.Throttle,
            engineRpm: sim.EngineRpm,
            idleRpm: sim.Definition.IdleRpm,
            maxRpm: sim.Definition.MaxRpm,
            mixture: controls.Mixture,
            trimElevator: controls.TrimElevator,
            trimRudder: controls.TrimRudder,
            flapPosition: sim.FlapPosition,
            gearPosition: sim.GearPosition);

    private void ApplyMovableControls(
        double elevator,
        double aileron,
        double rudder,
        double throttle,
        double engineRpm,
        double idleRpm,
        double maxRpm,
        double mixture,
        double trimElevator,
        double trimRudder,
        double flapPosition,
        double gearPosition)
    {
        if (_controlColumn is not null)
        {
            SpitfireCockpitMotionModel.StickAngles stick =
                SpitfireCockpitMotionModel.ComputeStickAnglesDeg(elevator, aileron);
            _controlColumn.RotationDegrees = new Vector3(stick.ColumnPitchDeg, 0.0f, stick.SpadeRollDeg * 0.6f);
        }
        if (_pedalLeft is not null || _pedalRight is not null)
        {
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
        }
        if (_throttleLever is not null || _propLever is not null || _mixtureLever is not null)
        {
            SpitfireCockpitMotionModel.EngineLeverAngles levers =
                SpitfireCockpitMotionModel.ComputeEngineLeversDeg(
                    throttle, engineRpm, idleRpm, maxRpm, mixture);
            if (_throttleLever is not null)
            {
                // Italian Regia Aeronautica fighters (C.202) pull throttle BACK for full power (INDIETRO = MASSIMO).
                float throttleDeg = _fit == Fit.ItalianFighter ? -levers.ThrottlePitchDeg : levers.ThrottlePitchDeg;
                _throttleLever.RotationDegrees = new Vector3(throttleDeg, 0.0f, 0.0f);
            }
            if (_propLever is not null)
            {
                _propLever.RotationDegrees = new Vector3(levers.PropPitchDeg, 0.0f, 0.0f);
            }
            if (_mixtureLever is not null)
            {
                _mixtureLever.RotationDegrees = new Vector3(levers.MixturePitchDeg, 0.0f, 0.0f);
            }
        }
        if (_elevatorTrimWheel is not null || _rudderTrimWheel is not null)
        {
            SpitfireCockpitMotionModel.TrimAngles trim =
                SpitfireCockpitMotionModel.ComputeTrimAnglesDeg(trimElevator, trimRudder);
            if (_elevatorTrimWheel is not null)
            {
                _elevatorTrimWheel.RotationDegrees = new Vector3(trim.ElevatorWheelDeg, 0.0f, 0.0f);
            }
            if (_rudderTrimWheel is not null)
            {
                _rudderTrimWheel.RotationDegrees = new Vector3(trim.RudderWheelDeg, 0.0f, 0.0f);
            }
        }
        if (_flapLever is not null)
        {
            _flapLever.RotationDegrees = new Vector3(
                FighterCockpitMotionModel.ComputeFlapLeverDeg(_aircraftId, flapPosition), 0.0f, 0.0f);
        }
        if (_gearLever is not null)
        {
            _gearLever.RotationDegrees = new Vector3(
                FighterCockpitMotionModel.ComputeGearLeverDeg(_aircraftId, gearPosition), 0.0f, 0.0f);
        }
    }

    private void UpdatePistonEngine(AircraftSimulator sim, int index, string side)
    {
        bool rafMerlin = _fit is Fit.Mosquito or Fit.Lancaster;
        bool bf110 = _fit == Fit.Bf110;
        bool ju88 = _fit == Fit.Ju88;
        bool he111 = _fit == Fit.He111;
        bool tanteJu = _fit == Fit.TanteJu;
        bool itTri = _fit == Fit.ItalianTrimotor;
        double map = sim.EngineManifoldPressureAt(index);
        SetAngle("NeedleRpm" + side, Linear(sim.EngineRpmAt(index), bf110 || ju88 ? 500 : (he111 ? 600 : 0), rafMerlin ? 4000 : (he111 || tanteJu || _fit == Fit.IjnTwin || itTri ? 3000 : 3500)));
        if (!tanteJu)
        {
            SetAngle("NeedleBoost" + side, _fit switch
            {
                Fit.Mosquito or Fit.Lancaster or Fit.Halifax or Fit.Wellington => Linear((map - 29.92126) * 0.491154, -4, 20),
                Fit.Bf110 or Fit.Ju88 or Fit.He111 or Fit.ItalianTrimotor => Linear(map * (3386.389 / 98066.5), 0.6, 1.8),
                Fit.VvsTwin => Linear(map * 25.4, 300, 1200),
                Fit.IjnTwin => Linear((map - 29.92126) * 25.4, -400.0, 400.0),
                Fit.Havoc or Fit.Mitchell or Fit.Marauder or Fit.Skytrain or Fit.Fortress or Fit.Liberator => Linear(map, 10, 60),
                _ => Linear(map, 10, 80),
            });
            if (!itTri)
            {
                SetAngle("NeedleCoolant" + side, _fit is Fit.Havoc or Fit.Mitchell or Fit.Marauder or Fit.Skytrain or Fit.Fortress or Fit.Liberator or Fit.Halifax or Fit.Wellington
                    ? Linear(sim.EngineCoolantAt(index) * 2.15, 0, 300)
                    : _fit is Fit.VvsTwin or Fit.IjnTwin
                        ? Linear(sim.EngineCoolantAt(index), 0, sim.Definition.CoolantMaxC > 140.0 ? 300 : 120)
                        : he111
                            ? Linear(sim.EngineCoolantAt(index), 0, 120)
                        : ju88
                            ? Linear(sim.EngineCoolantAt(index), 50, 130)
                            : Linear(sim.EngineCoolantAt(index), bf110 ? 40 : 0, rafMerlin ? 150 : 140));
            }
        }
        SetAngle("NeedleOilTemp" + side, Linear(sim.EngineOilAt(index), ju88 ? 50 : 0, ju88 ? 130 : (he111 ? 160 : 120)));
    }

    private void SetAngle(string name, float clockwiseDegrees)
    {
        if (_tiltedRest.TryGetValue(name, out Basis rest))
        {
            _moving[name].Basis = rest * new Basis(Vector3.Back, Mathf.DegToRad(-clockwiseDegrees));
            return;
        }
        _moving[name].RotationDegrees = new Vector3(0, 0, -clockwiseDegrees);
    }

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
