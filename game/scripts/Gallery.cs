using System;
using System.Collections.Generic;
using System.IO;
using Godot;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Interactive showroom for every shipped aircraft (all 27 flyable WW2 types).
/// Orbit with the right mouse button, zoom with the wheel, switch lighting presets
/// (Midday / Golden Hour / Night), step inside any hero 3D cockpit (V), run the living
/// exterior demo (Space), cycle flaps (F) and landing gear (G), and save snapshots to disk.
/// Preserves the scripted batch snapshot mode used by
/// <c>tools/capture_aircraft_snapshots.sh</c> bit-for-bit when invoked without the new
/// showroom flags:
///
///   godot --path game -- --gallery --gallery-shot-all &lt;dir&gt;
///   godot --path game -- --gallery --gallery-aircraft bf109-g6 --gallery-view front \
///       --gallery-shot shot.png
///   godot --path game -- --gallery --gallery-aircraft p51d-25 --gallery-time dusk \
///       --gallery-demo --keep-ui --gallery-shot shot.png
///   godot --path game -- --gallery --gallery-aircraft bf110-g4 --gallery-cockpit \
///       --gallery-time night --gallery-shot shot.png
///   godot --path game -- --gallery --gallery-aircraft p51d-25 --gallery-target -4.4,0,0.3 \
///       --gallery-yaw 200 --gallery-pitch 25 --gallery-distance 4 --gallery-aileron 1 \
///       --gallery-shot aileron.png   (control-surface close-up, stick full right)
/// </summary>
public sealed partial class Gallery : Node3D
{
    private sealed record AircraftInfo(string Id, string ShortName, string FullName);

    private static readonly AircraftInfo[] Aircraft =
    {
        new("spitfire-mk2a", "Spitfire Mk IIa", "Supermarine Spitfire Mk IIa"), new("spitfire-mk9", "Spitfire LF Mk IX", "Supermarine Spitfire LF Mk IX"),
        new("bf109-f2", "Bf 109 F-2", "Messerschmitt Bf 109 F-2"), new("bf109-g6", "Bf 109 G-6", "Messerschmitt Bf 109 G-6"),
        new("bf109-k4", "Bf 109 K-4", "Messerschmitt Bf 109 K-4"),
        new("ju88-a4", "Ju 88 A-4", "Junkers Ju 88 A-4"),
        new("c47", "C-47A Skytrain", "Douglas C-47A Skytrain"),
        new("b26b", "B-26B Marauder", "Martin B-26B Marauder"),
        new("b25j", "B-25J Mitchell", "North American B-25J Mitchell"),
        new("a20g", "A-20G Havoc", "Douglas A-20G-20-DO Havoc"),
        new("b17g", "B-17G Flying Fortress", "Boeing B-17G Flying Fortress"),
        new("b24j", "B-24J Liberator", "Consolidated B-24J-155-CO Liberator"),
        new("lancaster-b1", "Lancaster B.I", "Avro Lancaster B.I"),
        new("halifax-b3", "Halifax B.III", "Handley Page Halifax B.III"),
        new("he111-h16", "He 111 H-16", "Heinkel He 111 H-16"),
        new("bf110-g4", "Bf 110 G-4", "Messerschmitt Bf 110 G-4/R6"),
        new("ju52-3m", "Ju 52/3m", "Junkers Ju 52/3m g4e/g7e"),
        new("p51d-25", "P-51D-25 Mustang", "North American P-51D-25 Mustang"),
        new("fw190-a8", "Fw 190 A-8", "Focke-Wulf Fw 190 A-8"),
        new("fw190-d9", "Fw 190 D-9", "Focke-Wulf Fw 190 D-9"),
        new("p47b", "P-47B Thunderbolt", "Republic P-47B Thunderbolt"),
        new("p47d-25", "P-47D-25 Thunderbolt", "Republic P-47D-25-RE Thunderbolt"),
        new("typhoon-1b", "Typhoon Mk Ib", "Hawker Typhoon Mk Ib"),
        new("tempest-v", "Tempest V", "Hawker Tempest V"),
        new("spitfire-mk14", "Spitfire F Mk XIVe", "Supermarine Spitfire F Mk XIVe"),
        new("ar234-b2", "Ar 234 B-2", "Arado Ar 234 B-2 Blitz"),
        new("me262-a1a", "Me 262 A-1a", "Messerschmitt Me 262 A-1a Schwalbe"),
        new("mosquito-fb6", "Mosquito FB Mk VI", "de Havilland Mosquito FB Mk VI"),
        new("p38j", "P-38J-25", "Lockheed P-38J-25-LO Lightning"),
    };

    private readonly record struct ViewDefinition(string Name, float AzimuthDeg, float ElevationDeg);

    // Azimuth 0 = dead astern, 90 = starboard beam, 180 = dead astern flipped (nose-on).
    private static readonly ViewDefinition[] Views =
    {
        new("Front", 180.0f, 4.0f),
        new("Rear", 0.0f, 8.0f),
        new("Starboard side", 90.0f, 2.0f),
        new("Port side", 270.0f, 2.0f),
        new("Top", 0.0f, 84.0f),
        new("Front 3/4 high", 140.0f, 25.0f),
        new("Rear 3/4 high", 35.0f, 25.0f),
        new("Front 3/4 low", 160.0f, -8.0f),
        new("Rear 3/4 low", 20.0f, -6.0f),
    };

    private const float ExteriorCameraNear = 0.1f;
    private const float ExteriorCameraFov = 50.0f;
    private const float CockpitCameraNear = 0.05f;
    private const double FlapSlewPerSec = 1.8;
    private const double GearSlewPerSec = 1.4;

    private Camera3D _camera = null!;
    private Godot.Environment _environment = null!;
    private DirectionalLight3D _sun = null!;
    private DirectionalLight3D _moon = null!;
    private DirectionalLight3D _fill = null!;

    private CanvasLayer _ui = null!;
    private Label _headerTitle = null!;
    private Label _title = null!;
    private Label _distanceLabel = null!;
    private Label _status = null!;
    private HSlider _distanceSlider = null!;
    private ItemList _aircraftList = null!;
    private ItemList _viewList = null!;

    private Button _middayButton = null!;
    private Button _duskButton = null!;
    private Button _nightButton = null!;
    private Button _cockpitButton = null!;
    private Button _demoButton = null!;
    private Button _flapsButton = null!;
    private Button _gearButton = null!;

    private Label _specNameLabel = null!;
    private Label _specNationLabel = null!;
    private Label _specPowerplantValue = null!;
    private Label _specWingspanValue = null!;
    private Label _specMassValue = null!;
    private Label _specArmamentValue = null!;
    private Label _specModeBadge = null!;

    private AircraftVisual? _visual;
    private Node3D? _aircraftRoot;
    private readonly Dictionary<string, GalleryAircraftSpecCard> _specCache = new(StringComparer.Ordinal);
    private GalleryAircraftSpecCard _currentSpec;

    private int _aircraftIndex;
    private float _yawDeg;
    private float _pitchDeg = 20.0f;
    private float _distance = 16.0f;
    private float _fitDistance = 16.0f;
    private float _baseGroundY;
    private float _baseTargetHeight = 1.5f;
    private float _targetHeight = 1.5f;
    private float _cockpitYawDeg;
    private float _cockpitPitchDeg;
    private float _cockpitFovDeg = GalleryShowcaseModel.CockpitDefaultFovDeg;
    private bool _dragging;
    private bool _batchMode;
    private bool _syncingLists;
    private string? _shotAllDirectory;
    private string? _shotPath;
    private bool _keepUi;
    private int _viewIndex;

    private GalleryTimePreset _timePreset = GalleryTimePreset.Midday;
    private bool _cockpitMode;
    private bool _demoMode;
    private Vector3 _targetOffset = Vector3.Zero;
    private double? _forcedAileron;
    private bool _flapsExtended;
    private bool _gearRetracted;
    private double _flapPosition;
    private double _gearPosition = 1.0;
    private double _demoTimeSec;

    public override void _Ready()
    {
        // --no-merge renders the pre-merge baseline (spec 0011 W2-09 rework): the
        // same camera and views with the static-surface merge disabled, so the
        // merge-on/off renders can be compared per pixel.
        AircraftVisual.MergeEnabled = !HasFlag("--no-merge");
        GameSettings.Load();
        GameSettings.ApplyCommandLineOverrides(OS.GetCmdlineUserArgs());
        LocalizationService.ApplyFromSettings();

        _shotAllDirectory = ReadOption("--gallery-shot-all");
        _shotPath = ReadOption("--gallery-shot");
        _keepUi = HasFlag("--gallery-keep-ui") || HasFlag("--keep-ui");
        _batchMode = _shotAllDirectory is not null || _shotPath is not null;

        _timePreset = GalleryShowcaseModel.ParseTimePresetOrDefault(ReadOption("--gallery-time"));
        _cockpitMode = HasFlag("--gallery-cockpit");
        _demoMode = HasFlag("--gallery-demo");
        _targetOffset = ParseVector3Option("--gallery-target") ?? Vector3.Zero;
        _forcedAileron = double.TryParse(
            ReadOption("--gallery-aileron"),
            System.Globalization.NumberStyles.Float,
            System.Globalization.CultureInfo.InvariantCulture,
            out double forcedAileron)
            ? Math.Clamp(forcedAileron, -1.0, 1.0)
            : null;

        BuildEnvironment();
        BuildGround();
        BuildCamera();
        BuildUi();

        string? requested = ReadOption("--gallery-aircraft");
        for (int i = 0; i < Aircraft.Length; i++)
        {
            if (string.Equals(Aircraft[i].Id, requested, StringComparison.OrdinalIgnoreCase))
            {
                _aircraftIndex = i;
            }
        }

        string? viewName = ReadOption("--gallery-view");
        if (viewName is not null)
        {
            for (int i = 0; i < Views.Length; i++)
            {
                if (Views[i].Name.Equals(viewName, StringComparison.OrdinalIgnoreCase))
                {
                    _viewIndex = i;
                }
            }
        }

        // Optional explicit orbit or cockpit-look override (after the preset view is applied below).
        float? cliYaw = float.TryParse(ReadOption("--gallery-yaw"), out float yaw)
            ? yaw : null;
        float? cliPitch = float.TryParse(ReadOption("--gallery-pitch"), out float pitch)
            ? pitch : null;
        float? cliDistance =
            float.TryParse(ReadOption("--gallery-distance"), out float distance)
                ? distance : null;

        if (_timePreset != GalleryTimePreset.Midday)
        {
            ApplyLightingPreset(_timePreset);
        }

        SelectAircraft(_aircraftIndex);
        ApplyView(Views[_viewIndex]);

        if (_cockpitMode)
        {
            ApplyCockpitMode(true);
            if (cliYaw is not null || cliPitch is not null)
            {
                (_cockpitYawDeg, _cockpitPitchDeg) = GalleryShowcaseModel.ClampCockpitLookDegrees(
                    cliYaw ?? _cockpitYawDeg,
                    cliPitch ?? _cockpitPitchDeg);
            }
        }
        else
        {
            if (cliYaw is not null)
            {
                _yawDeg = cliYaw.Value;
            }

            if (cliPitch is not null)
            {
                _pitchDeg = Mathf.Clamp(cliPitch.Value, -12.0f, 85.0f);
            }

            if (cliDistance is not null)
            {
                SetDistance(cliDistance.Value);
            }
        }

        _syncingLists = true;
        _aircraftList.Select(_aircraftIndex);
        _aircraftList.EnsureCurrentIsVisible();
        _viewList.Select(_viewIndex);
        _viewList.EnsureCurrentIsVisible();
        _syncingLists = false;
        SyncControlUiState();

        if (_batchMode)
        {
            _ = RunBatchAsync();
        }
    }

    public override void _Process(double delta)
    {
        if (!_batchMode)
        {
            StepInteractiveShowcase(delta);
        }

        UpdateCamera();
    }

    private void StepInteractiveShowcase(double delta)
    {
        if (_visual is null)
        {
            return;
        }

        double targetFlaps = _flapsExtended ? 1.0 : 0.0;
        double targetGear = _gearRetracted ? 0.0 : 1.0;
        bool flapsMoving = Math.Abs(_flapPosition - targetFlaps) > 1e-5;
        bool gearMoving = Math.Abs(_gearPosition - targetGear) > 1e-5;

        if (flapsMoving)
        {
            _flapPosition = MoveToward(_flapPosition, targetFlaps, FlapSlewPerSec * delta);
        }

        if (gearMoving)
        {
            _gearPosition = MoveToward(_gearPosition, targetGear, GearSlewPerSec * delta);
            ApplyGearLiftAndShadow();
        }

        if (_demoMode)
        {
            _demoTimeSec += delta;
            GalleryDemoState demo = GalleryShowcaseModel.EvaluateDemoState(_demoTimeSec, _currentSpec.IsJet);
            _visual.UpdateShowcaseExternal(
                rpm: demo.Rpm,
                flapPosition: _flapPosition,
                gearPosition: _gearPosition,
                elevator: demo.Elevator,
                aileron: demo.Aileron,
                rudder: demo.Rudder,
                radiator: demo.Radiator,
                throttle: demo.Throttle,
                delta: delta);
            return;
        }

        if (flapsMoving || gearMoving || _timePreset != GalleryTimePreset.Midday)
        {
            _visual.UpdateShowcaseExternal(
                rpm: 0.0,
                flapPosition: _flapPosition,
                gearPosition: _gearPosition,
                elevator: 0.0,
                aileron: 0.0,
                rudder: 0.0,
                radiator: 0.0,
                throttle: 0.0,
                delta: delta);
        }
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        if (_batchMode)
        {
            return;
        }

        if (@event is InputEventMouseButton mouseButton)
        {
            if (mouseButton.ButtonIndex == MouseButton.Right)
            {
                _dragging = mouseButton.Pressed;
                GetViewport().SetInputAsHandled();
                return;
            }

            if (mouseButton.ButtonIndex == MouseButton.WheelUp && mouseButton.Pressed)
            {
                if (_cockpitMode)
                {
                    SetCockpitFov(_cockpitFovDeg - 4.0f);
                }
                else
                {
                    SetDistance(_distance * 0.9f);
                }
                GetViewport().SetInputAsHandled();
                return;
            }

            if (mouseButton.ButtonIndex == MouseButton.WheelDown && mouseButton.Pressed)
            {
                if (_cockpitMode)
                {
                    SetCockpitFov(_cockpitFovDeg + 4.0f);
                }
                else
                {
                    SetDistance(_distance * 1.1f);
                }
                GetViewport().SetInputAsHandled();
                return;
            }
        }

        if (@event is InputEventMouseMotion motion && _dragging)
        {
            if (_cockpitMode)
            {
                (_cockpitYawDeg, _cockpitPitchDeg) = GalleryShowcaseModel.ClampCockpitLookDegrees(
                    _cockpitYawDeg - motion.Relative.X * 0.28f,
                    _cockpitPitchDeg - motion.Relative.Y * 0.22f);
            }
            else
            {
                _yawDeg -= motion.Relative.X * 0.35f;
                _pitchDeg = Mathf.Clamp(_pitchDeg - motion.Relative.Y * 0.25f, -12.0f, 85.0f);
            }
            GetViewport().SetInputAsHandled();
            return;
        }

        if (@event is InputEventKey key && key.Pressed && !key.Echo)
        {
            if (key.Keycode == Key.Escape)
            {
                BackToMenu();
                GetViewport().SetInputAsHandled();
            }
            else if (key.Keycode == Key.S)
            {
                SaveSnapshot(DefaultSnapshotPath());
                GetViewport().SetInputAsHandled();
            }
            else if (key.Keycode == Key.V)
            {
                ApplyCockpitMode(!_cockpitMode);
                GetViewport().SetInputAsHandled();
            }
            else if (key.Keycode == Key.Space)
            {
                SetDemoMode(!_demoMode);
                GetViewport().SetInputAsHandled();
            }
            else if (key.Keycode == Key.F)
            {
                SetFlapsExtended(!_flapsExtended);
                GetViewport().SetInputAsHandled();
            }
            else if (key.Keycode == Key.G)
            {
                SetGearRetracted(!_gearRetracted);
                GetViewport().SetInputAsHandled();
            }
            else if (key.Keycode == Key.T)
            {
                GalleryTimePreset next = _timePreset switch
                {
                    GalleryTimePreset.Midday => GalleryTimePreset.Dusk,
                    GalleryTimePreset.Dusk => GalleryTimePreset.Night,
                    _ => GalleryTimePreset.Midday,
                };
                ApplyLightingPreset(next);
                GetViewport().SetInputAsHandled();
            }
        }
    }

    private void BuildEnvironment()
    {
        SkyAtmosphereApplier.ResetToMidday();
        var skyMaterial = new ProceduralSkyMaterial
        {
            SkyTopColor = new Color(0.15f, 0.32f, 0.62f),
            SkyHorizonColor = new Color(0.68f, 0.76f, 0.84f),
            // Concrete apron bounce. A near-black ground hemisphere left every
            // underside in sky-ambient shadow, so a wing seen edge-on from a low
            // camera rendered as a black slab (spec 0006).
            GroundBottomColor = new Color(0.34f, 0.34f, 0.33f),
            GroundHorizonColor = new Color(0.50f, 0.53f, 0.56f),
            SunAngleMax = 30.0f,
            SunCurve = 0.12f,
        };

        _environment = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Sky,
            Sky = new Sky { SkyMaterial = skyMaterial },
            AmbientLightSource = Godot.Environment.AmbientSource.Sky,
            AmbientLightSkyContribution = 0.7f,
            TonemapMode = Godot.Environment.ToneMapper.Aces,
            TonemapExposure = 0.85f,
            SsaoEnabled = true,
            FogEnabled = true,
            FogDensity = 0.0011f,
            FogLightColor = new Color(0.68f, 0.73f, 0.80f),
            FogSkyAffect = 0.4f,
        };
        AddChild(new WorldEnvironment { Environment = _environment });

        _sun = new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-42.0f, -35.0f, 0.0f),
            LightEnergy = 1.35f,
            ShadowEnabled = true,
            DirectionalShadowMaxDistance = 60.0f,
        };
        AddChild(_sun);

        _moon = new DirectionalLight3D
        {
            Visible = false,
            ShadowEnabled = false,
            LightEnergy = 0.0f,
            DirectionalShadowMaxDistance = 60.0f,
        };
        AddChild(_moon);

        _fill = new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-18.0f, 140.0f, 0.0f),
            LightEnergy = 0.40f,
            LightColor = new Color(0.78f, 0.82f, 0.90f),
            ShadowEnabled = false,
        };
        AddChild(_fill);

        GraphicsQualityApplier.Apply(
            _environment,
            GetViewport(),
            _sun,
            GameSettings.GraphicsQuality,
            applyShadowDistance: false,
            applyVolumetricAndSdfgi: false,
            moon: _moon);
    }

    private void ApplyLightingPreset(GalleryTimePreset preset)
    {
        _timePreset = preset;
        GalleryLightingPresetInfo info = GalleryShowcaseModel.GetLightingPreset(preset);

        if (preset == GalleryTimePreset.Midday)
        {
            SkyAtmosphereApplier.ResetToMidday();
            var skyMaterial = new ProceduralSkyMaterial
            {
                SkyTopColor = new Color(0.15f, 0.32f, 0.62f),
                SkyHorizonColor = new Color(0.68f, 0.76f, 0.84f),
                GroundBottomColor = new Color(0.34f, 0.34f, 0.33f),
                GroundHorizonColor = new Color(0.50f, 0.53f, 0.56f),
                SunAngleMax = 30.0f,
                SunCurve = 0.12f,
            };
            _environment.Sky.SkyMaterial = skyMaterial;
            _environment.AmbientLightSkyContribution = 0.7f;
            _environment.TonemapExposure = 0.85f;
            _environment.FogLightColor = new Color(0.68f, 0.73f, 0.80f);
            _environment.GlowEnabled = false;

            _sun.RotationDegrees = new Vector3(-42.0f, -35.0f, 0.0f);
            _sun.LightColor = Colors.White;
            _sun.LightEnergy = 1.35f;
            _sun.Visible = true;
            _sun.ShadowEnabled = true;

            _moon.Visible = false;
            _moon.ShadowEnabled = false;
            _moon.LightEnergy = 0.0f;

            _fill.LightEnergy = 0.40f;
            _fill.LightColor = new Color(0.78f, 0.82f, 0.90f);
            _fill.Visible = !_cockpitMode;
        }
        else
        {
            SkyAtmosphereState atm = SkyAtmosphereModel.Evaluate(info.SunElevationDeg);
            if (preset == GalleryTimePreset.Night)
            {
                atm = atm with
                {
                    MoonElevationDegrees = info.MoonElevationDeg,
                    MoonIllumination = info.MoonIllumination,
                    MoonGlowStrength = atm.NightFactor * info.MoonIllumination,
                };
            }

            Vector3 sunDir = DirectionFromElevationAzimuth(info.SunElevationDeg, info.SunAzimuthDeg);
            Vector3 moonDir = DirectionFromElevationAzimuth(info.MoonElevationDeg, info.MoonAzimuthDeg);

            SkyAtmosphereApplier.PublishCurrent(atm, sunDir, moonDir, info.MoonIllumination, 0.0f);
            _environment.Sky.SkyMaterial = SkyAtmosphereApplier.EnsureAndApplySkyMaterial(
                _environment.Sky.SkyMaterial, atm, globe: false);

            SkyAtmosphereApplier.ApplyCelestialLights(
                _sun, _moon, atm, sunDir, moonDir,
                useExactSunDirection: true,
                useExactMoonDirection: true);

            _environment.AmbientLightSkyContribution = atm.AmbientSkyContribution;
            _environment.FogLightColor = SkyAtmosphereApplier.ToColor(atm.FogLightColor);
            _environment.GlowEnabled = true;
            _environment.GlowIntensity = preset == GalleryTimePreset.Night ? 0.35f : 0.28f;
            _environment.TonemapExposure = preset == GalleryTimePreset.Night ? 1.0f : 0.96f;

            if (preset == GalleryTimePreset.Dusk && !_cockpitMode)
            {
                _fill.RotationDegrees = new Vector3(-18.0f, 140.0f, 0.0f);
                _fill.LightEnergy = 0.20f;
                _fill.LightColor = new Color(0.74f, 0.70f, 0.82f);
                _fill.Visible = true;
            }
            else if (preset == GalleryTimePreset.Night && !_cockpitMode)
            {
                // Subtle cool moonlight sky-bounce fill on exterior airframes so dark
                // night-bomber camouflage and Perspex turrets read cleanly; always off in
                // Cockpit mode so interior night illumination matches Main.cs verbatim.
                _fill.RotationDegrees = new Vector3(-34.0f, -135.0f, 0.0f);
                _fill.LightEnergy = 0.16f;
                _fill.LightColor = new Color(0.46f, 0.62f, 0.96f);
                _fill.Visible = true;
            }
            else
            {
                _fill.Visible = false;
            }
        }

        AircraftVisual.SyncExteriorCanopyAtmosphere();
        if (_visual is not null)
        {
            if (preset != GalleryTimePreset.Midday)
            {
                _visual.SetIsPlayerAircraft(true);
            }

            _visual.SyncCockpitAtmosphere();
            RefreshVisualImmediate();
        }

        UpdateHeaderColorsForLighting();
        SyncControlUiState();
    }

    private static Vector3 DirectionFromElevationAzimuth(float elevationDeg, float azimuthDeg)
    {
        Basis basis = Basis.FromEuler(new Vector3(
            Mathf.DegToRad(-elevationDeg),
            Mathf.DegToRad(azimuthDeg),
            0.0f));
        return basis.Z.Normalized();
    }

    private void BuildGround()
    {
        var disc = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 1500.0f,
                BottomRadius = 1500.0f,
                Height = 0.5f,
                RadialSegments = 64,
            },
            Position = new Vector3(0.0f, -0.25f, 0.0f),
            MaterialOverride = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.16f, 0.17f, 0.16f),
                Roughness = 0.95f,
            },
        };
        AddChild(disc);

        var pad = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 16.0f,
                BottomRadius = 16.0f,
                Height = 0.12f,
                RadialSegments = 48,
            },
            Position = new Vector3(0.0f, 0.06f, 0.0f),
            MaterialOverride = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.23f, 0.24f, 0.23f),
                Roughness = 0.9f,
            },
        };
        AddChild(pad);
    }

    private void BuildCamera()
    {
        _camera = new Camera3D
        {
            Fov = ExteriorCameraFov,
            Near = ExteriorCameraNear,
            Far = 2600.0f,
        };
        AddChild(_camera);
        _camera.MakeCurrent();
    }

    private void BuildUi()
    {
        _ui = new CanvasLayer();
        AddChild(_ui);

        _headerTitle = new Label
        {
            Text = LocalizationService.Tr("gallery.title"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        _headerTitle.AddThemeFontSizeOverride("font_size", 26);
        _headerTitle.AddThemeColorOverride("font_color", new Color(0.13f, 0.15f, 0.17f));
        _headerTitle.AnchorLeft = 0.5f;
        _headerTitle.AnchorRight = 0.5f;
        _headerTitle.OffsetLeft = -260.0f;
        _headerTitle.OffsetRight = 260.0f;
        _headerTitle.OffsetTop = 14.0f;
        _ui.AddChild(_headerTitle);

        _title = new Label
        {
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        _title.AddThemeFontSizeOverride("font_size", 17);
        _title.AddThemeColorOverride("font_color", new Color(0.23f, 0.27f, 0.33f));
        _title.AnchorLeft = 0.5f;
        _title.AnchorRight = 0.5f;
        _title.OffsetLeft = -400.0f;
        _title.OffsetRight = 400.0f;
        _title.OffsetTop = 46.0f;
        _ui.AddChild(_title);

        var style = new StyleBoxFlat
        {
            BgColor = new Color(0.075f, 0.095f, 0.11f, 0.88f),
            BorderColor = new Color(0.22f, 0.27f, 0.25f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            CornerRadiusTopLeft = 4,
            CornerRadiusTopRight = 4,
            CornerRadiusBottomLeft = 4,
            CornerRadiusBottomRight = 4,
            ContentMarginLeft = 12.0f,
            ContentMarginRight = 12.0f,
            ContentMarginTop = 10.0f,
            ContentMarginBottom = 10.0f,
        };

        // Left panel: aircraft list, preset views, lighting & interactive showroom toggles.
        var panel = new PanelContainer
        {
            AnchorLeft = 0.0f,
            AnchorTop = 0.0f,
            AnchorRight = 0.0f,
            AnchorBottom = 1.0f,
            OffsetLeft = 14.0f,
            OffsetTop = 78.0f,
            OffsetBottom = -12.0f,
            CustomMinimumSize = new Vector2(276.0f, 0.0f),
        };
        panel.AddThemeStyleboxOverride("panel", style);
        _ui.AddChild(panel);

        var column = new VBoxContainer();
        column.AddThemeConstantOverride("separation", 5);
        panel.AddChild(column);

        column.AddChild(CreateSectionHeader(LocalizationService.Tr("gallery.aircraft_section", Aircraft.Length)));

        _aircraftList = new ItemList
        {
            CustomMinimumSize = new Vector2(0.0f, 156.0f),
            SizeFlagsVertical = Control.SizeFlags.ExpandFill,
            SelectMode = ItemList.SelectModeEnum.Single,
        };
        foreach (AircraftInfo info in Aircraft)
        {
            _aircraftList.AddItem(info.ShortName);
        }

        _aircraftList.ItemSelected += index =>
        {
            if (!_syncingLists)
            {
                SelectAircraft((int)index, resetView: false);
            }
        };
        column.AddChild(_aircraftList);

        column.AddChild(CreateSectionHeader(LocalizationService.Tr("gallery.views_section")));

        _viewList = new ItemList
        {
            CustomMinimumSize = new Vector2(0.0f, 160.0f),
            SizeFlagsVertical = Control.SizeFlags.ExpandFill,
            SelectMode = ItemList.SelectModeEnum.Single,
        };
        foreach (ViewDefinition view in Views)
        {
            _viewList.AddItem(LocalizedGalleryViewName(view.Name));
        }

        _viewList.ItemSelected += index =>
        {
            if (!_syncingLists)
            {
                if (_cockpitMode)
                {
                    ApplyCockpitMode(false);
                }
                ApplyView(Views[index]);
            }
        };
        column.AddChild(_viewList);

        column.AddChild(CreateSectionHeader(LocalizationService.Tr("gallery.lighting_section")));

        var timeRow = new HBoxContainer();
        timeRow.AddThemeConstantOverride("separation", 4);
        column.AddChild(timeRow);

        _middayButton = CreateCompactToggle(LocalizationService.Tr("gallery.light.midday"), () => ApplyLightingPreset(GalleryTimePreset.Midday));
        _duskButton = CreateCompactToggle(LocalizationService.Tr("gallery.light.dusk"), () => ApplyLightingPreset(GalleryTimePreset.Dusk));
        _nightButton = CreateCompactToggle(LocalizationService.Tr("gallery.light.night"), () => ApplyLightingPreset(GalleryTimePreset.Night));
        timeRow.AddChild(_middayButton);
        timeRow.AddChild(_duskButton);
        timeRow.AddChild(_nightButton);

        column.AddChild(CreateSectionHeader(LocalizationService.Tr("gallery.showroom_section")));

        var modeRow = new HBoxContainer();
        modeRow.AddThemeConstantOverride("separation", 4);
        column.AddChild(modeRow);

        _cockpitButton = CreateCompactToggle(LocalizationService.Tr("gallery.toggle.cockpit"), () => ApplyCockpitMode(!_cockpitMode));
        _demoButton = CreateCompactToggle(LocalizationService.Tr("gallery.toggle.demo"), () => SetDemoMode(!_demoMode));
        modeRow.AddChild(_cockpitButton);
        modeRow.AddChild(_demoButton);

        var configRow = new HBoxContainer();
        configRow.AddThemeConstantOverride("separation", 4);
        column.AddChild(configRow);

        _flapsButton = CreateCompactToggle(LocalizationService.Tr("gallery.toggle.flaps"), () => SetFlapsExtended(!_flapsExtended));
        _gearButton = CreateCompactToggle(LocalizationService.Tr("gallery.toggle.gear_up"), () => SetGearRetracted(!_gearRetracted));
        configRow.AddChild(_flapsButton);
        configRow.AddChild(_gearButton);

        var snapshot = new Button
        {
            Text = LocalizationService.Tr("gallery.snapshot"),
            CustomMinimumSize = new Vector2(0.0f, 32.0f),
        };
        snapshot.AddThemeFontSizeOverride("font_size", 14);
        snapshot.Pressed += () => SaveSnapshot(DefaultSnapshotPath());
        column.AddChild(snapshot);

        var back = new Button
        {
            Text = LocalizationService.Tr("gallery.back"),
            CustomMinimumSize = new Vector2(0.0f, 28.0f),
        };
        back.AddThemeFontSizeOverride("font_size", 13);
        back.Pressed += BackToMenu;
        column.AddChild(back);

        // Top-right sleek data-driven aircraft specification card.
        BuildSpecInfoCard(style);

        // Bottom bar: distance / FOV slider + hint.
        var bottom = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorRight = 0.5f,
            AnchorTop = 1.0f,
            AnchorBottom = 1.0f,
            OffsetLeft = -330.0f,
            OffsetRight = 330.0f,
            OffsetTop = -62.0f,
            OffsetBottom = -12.0f,
        };
        var bottomStyle = (StyleBoxFlat)style.Duplicate();
        bottom.AddThemeStyleboxOverride("panel", bottomStyle);
        _ui.AddChild(bottom);

        var bottomColumn = new VBoxContainer();
        bottomColumn.AddThemeConstantOverride("separation", 2);
        bottom.AddChild(bottomColumn);

        _distanceSlider = new HSlider
        {
            MinValue = 4.0,
            MaxValue = 80.0,
            Step = 0.5,
            Value = _distance,
        };
        _distanceSlider.ValueChanged += value =>
        {
            if (_cockpitMode)
            {
                SetCockpitFov((float)value);
            }
            else
            {
                SetDistance((float)value);
            }
        };
        bottomColumn.AddChild(_distanceSlider);

        _distanceLabel = new Label
        {
            Text = LocalizationService.Tr("gallery.hint.exterior", "16.0"),
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        _distanceLabel.AddThemeFontSizeOverride("font_size", 12);
        _distanceLabel.AddThemeColorOverride("font_color", new Color(0.75f, 0.82f, 0.76f));
        bottomColumn.AddChild(_distanceLabel);

        _status = new Label
        {
            Text = "",
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        _status.AddThemeFontSizeOverride("font_size", 12);
        _status.AddThemeColorOverride("font_color", new Color(0.85f, 0.75f, 0.55f));
        _status.AnchorLeft = 0.5f;
        _status.AnchorRight = 0.5f;
        _status.AnchorTop = 1.0f;
        _status.AnchorBottom = 1.0f;
        _status.OffsetLeft = -400.0f;
        _status.OffsetRight = 400.0f;
        _status.OffsetTop = -86.0f;
        _status.OffsetBottom = -62.0f;
        _ui.AddChild(_status);
    }

    private void BuildSpecInfoCard(StyleBoxFlat baseStyle)
    {
        var card = new PanelContainer
        {
            AnchorLeft = 1.0f,
            AnchorRight = 1.0f,
            AnchorTop = 0.0f,
            AnchorBottom = 0.0f,
            OffsetLeft = -312.0f,
            OffsetRight = -14.0f,
            OffsetTop = 78.0f,
            CustomMinimumSize = new Vector2(298.0f, 0.0f),
        };
        var cardStyle = (StyleBoxFlat)baseStyle.Duplicate();
        cardStyle.BgColor = new Color(0.065f, 0.085f, 0.105f, 0.84f);
        cardStyle.BorderColor = new Color(0.32f, 0.38f, 0.35f, 0.90f);
        card.AddThemeStyleboxOverride("panel", cardStyle);
        _ui.AddChild(card);

        var vbox = new VBoxContainer();
        vbox.AddThemeConstantOverride("separation", 5);
        card.AddChild(vbox);

        vbox.AddChild(CreateSectionHeader(LocalizationService.Tr("gallery.specs_section")));

        _specNameLabel = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        _specNameLabel.AddThemeFontSizeOverride("font_size", 15);
        _specNameLabel.AddThemeColorOverride("font_color", new Color(0.94f, 0.95f, 0.92f));
        vbox.AddChild(_specNameLabel);

        _specNationLabel = new Label { Text = "" };
        _specNationLabel.AddThemeFontSizeOverride("font_size", 12);
        _specNationLabel.AddThemeColorOverride("font_color", new Color(0.84f, 0.74f, 0.48f));
        vbox.AddChild(_specNationLabel);

        var sep = new HSeparator();
        vbox.AddChild(sep);

        var grid = new GridContainer { Columns = 2 };
        grid.AddThemeConstantOverride("h_separation", 10);
        grid.AddThemeConstantOverride("v_separation", 4);
        vbox.AddChild(grid);

        _specPowerplantValue = AddSpecRow(grid, LocalizationService.Tr("gallery.spec.powerplant"));
        _specWingspanValue = AddSpecRow(grid, LocalizationService.Tr("gallery.spec.wingspan"));
        _specMassValue = AddSpecRow(grid, LocalizationService.Tr("gallery.spec.loaded_mass"));
        _specArmamentValue = AddSpecRow(grid, LocalizationService.Tr("gallery.spec.armament"));

        var sepBottom = new HSeparator();
        vbox.AddChild(sepBottom);

        _specModeBadge = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        _specModeBadge.AddThemeFontSizeOverride("font_size", 11);
        _specModeBadge.AddThemeColorOverride("font_color", new Color(0.68f, 0.78f, 0.74f));
        vbox.AddChild(_specModeBadge);
    }

    private static Label CreateSectionHeader(string text)
    {
        var label = new Label { Text = text };
        label.AddThemeFontSizeOverride("font_size", 11);
        label.AddThemeColorOverride("font_color", new Color(0.55f, 0.64f, 0.60f));
        return label;
    }

    private static Button CreateCompactToggle(string text, Action onPressed)
    {
        var button = new Button
        {
            Text = text,
            ToggleMode = true,
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
        };
        button.AddThemeFontSizeOverride("font_size", 12);
        var normalStyle = new StyleBoxFlat
        {
            BgColor = new Color(0.11f, 0.14f, 0.16f, 0.90f),
            BorderColor = new Color(0.24f, 0.30f, 0.28f, 0.85f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            CornerRadiusTopLeft = 3,
            CornerRadiusTopRight = 3,
            CornerRadiusBottomLeft = 3,
            CornerRadiusBottomRight = 3,
            ContentMarginLeft = 6.0f,
            ContentMarginRight = 6.0f,
            ContentMarginTop = 3.0f,
            ContentMarginBottom = 3.0f,
        };
        var pressedStyle = new StyleBoxFlat
        {
            BgColor = new Color(0.24f, 0.31f, 0.24f, 0.96f),
            BorderColor = new Color(0.84f, 0.70f, 0.38f, 0.95f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            CornerRadiusTopLeft = 3,
            CornerRadiusTopRight = 3,
            CornerRadiusBottomLeft = 3,
            CornerRadiusBottomRight = 3,
            ContentMarginLeft = 6.0f,
            ContentMarginRight = 6.0f,
            ContentMarginTop = 3.0f,
            ContentMarginBottom = 3.0f,
        };
        button.AddThemeStyleboxOverride("normal", normalStyle);
        button.AddThemeStyleboxOverride("pressed", pressedStyle);
        button.AddThemeColorOverride("font_pressed_color", new Color(0.98f, 0.94f, 0.82f));
        button.Pressed += onPressed;
        return button;
    }

    private static Label AddSpecRow(GridContainer grid, string key)
    {
        var keyLabel = new Label
        {
            Text = key,
            VerticalAlignment = VerticalAlignment.Top,
        };
        keyLabel.AddThemeFontSizeOverride("font_size", 12);
        keyLabel.AddThemeColorOverride("font_color", new Color(0.58f, 0.66f, 0.63f));
        grid.AddChild(keyLabel);

        var valueLabel = new Label
        {
            Text = "-",
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
        };
        valueLabel.AddThemeFontSizeOverride("font_size", 12);
        valueLabel.AddThemeColorOverride("font_color", new Color(0.88f, 0.91f, 0.88f));
        grid.AddChild(valueLabel);
        return valueLabel;
    }

    private void UpdateHeaderColorsForLighting()
    {
        if (_headerTitle is null || _title is null)
        {
            return;
        }

        if (_timePreset == GalleryTimePreset.Midday)
        {
            _headerTitle.AddThemeColorOverride("font_color", new Color(0.13f, 0.15f, 0.17f));
            _title.AddThemeColorOverride("font_color", new Color(0.23f, 0.27f, 0.33f));
            _headerTitle.RemoveThemeColorOverride("font_shadow_color");
            _title.RemoveThemeColorOverride("font_shadow_color");
        }
        else
        {
            _headerTitle.AddThemeColorOverride("font_color", new Color(0.95f, 0.93f, 0.88f));
            _title.AddThemeColorOverride("font_color", new Color(0.84f, 0.82f, 0.76f));
            _headerTitle.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.75f));
            _title.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.75f));
        }
    }

    private void SyncControlUiState()
    {
        if (_middayButton is null)
        {
            return;
        }

        _middayButton.SetPressedNoSignal(_timePreset == GalleryTimePreset.Midday);
        _duskButton.SetPressedNoSignal(_timePreset == GalleryTimePreset.Dusk);
        _nightButton.SetPressedNoSignal(_timePreset == GalleryTimePreset.Night);
        _cockpitButton.SetPressedNoSignal(_cockpitMode);
        _demoButton.SetPressedNoSignal(_demoMode);
        _flapsButton.SetPressedNoSignal(_flapsExtended);
        _gearButton.SetPressedNoSignal(_gearRetracted);

        if (_specModeBadge is not null)
        {
            _specModeBadge.Text = FormatLocalizedModeBadge();
        }
    }

    private void SelectAircraft(int index, bool resetView = true)
    {
        _aircraftIndex = Mathf.Clamp(index, 0, Aircraft.Length - 1);
        AircraftInfo info = Aircraft[_aircraftIndex];

        if (_aircraftRoot is not null)
        {
            _aircraftRoot.QueueFree();
            _aircraftRoot = null;
            _visual = null;
        }

        _currentSpec = LoadSpecCard(info);
        UpdateSpecCardUi();

        var root = new Node3D { Name = "AircraftRoot" };
        AddChild(root);
        _aircraftRoot = root;

        var visual = new AircraftVisual();
        root.AddChild(visual);
        visual.Build(info.Id);
        bool showcaseActive = _timePreset != GalleryTimePreset.Midday
            || _cockpitMode
            || _demoMode
            || _flapsExtended
            || _gearRetracted
            || !_batchMode;
        if (showcaseActive)
        {
            visual.SetIsPlayerAircraft(true);
        }

        visual.UpdateExternal(0.0, _flapPosition, _gearPosition, 0.0);
        _visual = visual;

        if (HasFlag("--gallery-dump"))
        {
            DumpTree(visual, 0);
            GetTree().CallDeferred(SceneTree.MethodName.Quit);
        }

        // Ground the model: shift so the lowest mesh vertex sits on y = 0.
        Aabb bounds = ComputeLocalAabb(root);
        if (bounds.Size.LengthSquared() > 1e-6f)
        {
            _baseGroundY = -bounds.Position.Y;
            _baseTargetHeight = bounds.Size.Y * 0.5f + 0.3f;
            float horizontal = Mathf.Max(bounds.Size.X, bounds.Size.Z);
            _fitDistance = Mathf.Clamp(horizontal * 1.15f, 8.0f, 60.0f);
        }
        else
        {
            _baseGroundY = 0.0f;
            _baseTargetHeight = 1.5f;
            _fitDistance = 16.0f;
        }

        ApplyGearLiftAndShadow();

        if (_cockpitMode)
        {
            visual.SetCockpitView(true);
            visual.SyncCockpitAtmosphere();
            _cockpitYawDeg = 0.0f;
            _cockpitPitchDeg = 0.0f;
        }

        if (_demoMode || _timePreset != GalleryTimePreset.Midday || _flapsExtended || _gearRetracted)
        {
            RefreshVisualImmediate();
        }

        _title.Text = info.FullName;
        _syncingLists = true;
        _aircraftList?.Select(_aircraftIndex);
        _aircraftList?.EnsureCurrentIsVisible();
        _syncingLists = false;

        if (resetView && !_cockpitMode)
        {
            SetDistance(_fitDistance);
        }

        SyncControlUiState();
    }

    private GalleryAircraftSpecCard LoadSpecCard(AircraftInfo info)
    {
        if (_specCache.TryGetValue(info.Id, out GalleryAircraftSpecCard cached))
        {
            return cached;
        }

        string path = $"res://assets/aircraft/{info.Id}/aircraft.json";
        GalleryAircraftSpecCard card;
        if (Godot.FileAccess.FileExists(path))
        {
            string json = Godot.FileAccess.GetFileAsString(path);
            card = GalleryShowcaseModel.ParseAndFormatAircraftSpecCard(json);
        }
        else
        {
            card = new GalleryAircraftSpecCard(
                Id: info.Id,
                DisplayName: info.FullName,
                Nation: "Unknown",
                EngineCount: 1,
                PowerplantType: "Piston",
                IsJet: false,
                WingSpanM: 0.0,
                LoadedMassKg: 0.0,
                WeaponBarrels: 0,
                ArmamentSummary: "None (fixed forward)");
        }

        _specCache[info.Id] = card;
        return card;
    }

    private void UpdateSpecCardUi()
    {
        if (_specNameLabel is null)
        {
            return;
        }

        _specNameLabel.Text = _currentSpec.DisplayName;
        _specNationLabel.Text = LocalizedGalleryNation(_currentSpec.Nation);
        _specPowerplantValue.Text = LocalizedGalleryPowerplant(_currentSpec);
        _specWingspanValue.Text = _currentSpec.WingSpanLabel;
        _specMassValue.Text = _currentSpec.LoadedMassLabel;
        _specArmamentValue.Text = LocalizedGalleryArmament(_currentSpec.ArmamentSummary);
    }

    private void ApplyCockpitMode(bool enabled)
    {
        _cockpitMode = enabled;
        _dragging = false;

        if (_visual is not null)
        {
            _visual.SetCockpitView(enabled);
            if (enabled)
            {
                _visual.SyncCockpitAtmosphere();
            }
        }

        if (enabled)
        {
            _cockpitYawDeg = 0.0f;
            _cockpitPitchDeg = 0.0f;
            _camera.Near = CockpitCameraNear;
            _camera.Fov = _cockpitFovDeg;
            _fill.Visible = false;
            ConfigureSliderForCockpit();
        }
        else
        {
            _camera.Near = ExteriorCameraNear;
            _camera.Fov = ExteriorCameraFov;
            if (_timePreset == GalleryTimePreset.Midday)
            {
                _fill.RotationDegrees = new Vector3(-18.0f, 140.0f, 0.0f);
                _fill.LightEnergy = 0.40f;
                _fill.LightColor = new Color(0.78f, 0.82f, 0.90f);
                _fill.Visible = true;
            }
            else if (_timePreset == GalleryTimePreset.Dusk)
            {
                _fill.RotationDegrees = new Vector3(-18.0f, 140.0f, 0.0f);
                _fill.LightEnergy = 0.20f;
                _fill.LightColor = new Color(0.74f, 0.70f, 0.82f);
                _fill.Visible = true;
            }
            else
            {
                _fill.RotationDegrees = new Vector3(-34.0f, -135.0f, 0.0f);
                _fill.LightEnergy = 0.16f;
                _fill.LightColor = new Color(0.46f, 0.62f, 0.96f);
                _fill.Visible = true;
            }
            ConfigureSliderForExterior();
        }

        RefreshVisualImmediate();
        SyncControlUiState();
    }

    private void SetDemoMode(bool enabled)
    {
        _demoMode = enabled;
        if (!enabled)
        {
            _demoTimeSec = 0.0;
        }

        RefreshVisualImmediate();
        SyncControlUiState();
    }

    private void SetFlapsExtended(bool extended)
    {
        _flapsExtended = extended;
        if (_batchMode)
        {
            _flapPosition = extended ? 1.0 : 0.0;
            RefreshVisualImmediate();
        }

        SyncControlUiState();
    }

    private void SetGearRetracted(bool retracted)
    {
        _gearRetracted = retracted;
        if (_batchMode)
        {
            _gearPosition = retracted ? 0.0 : 1.0;
            ApplyGearLiftAndShadow();
            RefreshVisualImmediate();
        }

        SyncControlUiState();
    }

    private void ApplyGearLiftAndShadow()
    {
        float liftY = GalleryShowcaseModel.ComputeGearRetractLiftMeters(_gearPosition);
        if (_aircraftRoot is not null)
        {
            _aircraftRoot.Position = new Vector3(0.0f, _baseGroundY + liftY, 0.0f);
        }

        _targetHeight = _baseTargetHeight + liftY;
        _visual?.UpdateGroundContactFlat(0.12, _gearPosition);
    }

    private void RefreshVisualImmediate()
    {
        if (_visual is null)
        {
            return;
        }

        if (_demoMode)
        {
            GalleryDemoState demo = GalleryShowcaseModel.EvaluateDemoState(_demoTimeSec, _currentSpec.IsJet);
            _visual.UpdateShowcaseExternal(
                rpm: demo.Rpm,
                flapPosition: _flapPosition,
                gearPosition: _gearPosition,
                elevator: demo.Elevator,
                aileron: demo.Aileron,
                rudder: demo.Rudder,
                radiator: demo.Radiator,
                throttle: demo.Throttle,
                delta: 0.0);
        }
        else
        {
            _visual.UpdateShowcaseExternal(
                rpm: 0.0,
                flapPosition: _flapPosition,
                gearPosition: _gearPosition,
                elevator: 0.0,
                aileron: 0.0,
                rudder: 0.0,
                radiator: 0.0,
                throttle: 0.0,
                delta: 0.0);
        }
    }

    private void ConfigureSliderForCockpit()
    {
        if (_distanceSlider is null)
        {
            return;
        }

        _distanceSlider.MinValue = GalleryShowcaseModel.CockpitFovMinDeg;
        _distanceSlider.MaxValue = GalleryShowcaseModel.CockpitFovMaxDeg;
        _distanceSlider.Step = 1.0;
        _distanceSlider.SetValueNoSignal(_cockpitFovDeg);
        UpdateBottomHintLabel();
    }

    private void ConfigureSliderForExterior()
    {
        if (_distanceSlider is null)
        {
            return;
        }

        _distanceSlider.MinValue = 4.0;
        _distanceSlider.MaxValue = 80.0;
        _distanceSlider.Step = 0.5;
        _distanceSlider.SetValueNoSignal(_distance);
        UpdateBottomHintLabel();
    }

    private void SetCockpitFov(float fovDeg)
    {
        _cockpitFovDeg = GalleryShowcaseModel.ClampCockpitFovDegrees(fovDeg);
        if (_cockpitMode)
        {
            _camera.Fov = _cockpitFovDeg;
            _distanceSlider?.SetValueNoSignal(_cockpitFovDeg);
            UpdateBottomHintLabel();
        }
    }

    private void UpdateBottomHintLabel()
    {
        if (_distanceLabel is null)
        {
            return;
        }

        if (_cockpitMode)
        {
            _distanceLabel.Text = LocalizationService.Tr(
                "gallery.hint.cockpit",
                _cockpitFovDeg.ToString("0", System.Globalization.CultureInfo.InvariantCulture));
        }
        else
        {
            _distanceLabel.Text = LocalizationService.Tr(
                "gallery.hint.exterior",
                _distance.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture));
        }
    }

    private static double MoveToward(double current, double target, double maxDelta)
    {
        if (Math.Abs(target - current) <= maxDelta)
        {
            return target;
        }

        return current + Math.Sign(target - current) * maxDelta;
    }

    private static void DumpTree(Node node, int depth)
    {
        string indent = new(' ', depth * 2);
        if (node is GeometryInstance3D geometry)
        {
            GD.Print($"{indent}{node.Name} [{node.GetType().Name}] " +
                $"range={geometry.VisibilityRangeBegin:0}-{geometry.VisibilityRangeEnd:0} " +
                $"visible={geometry.Visible} aabb={geometry.GetAabb().Size}");
        }
        else
        {
            GD.Print($"{indent}{node.Name} [{node.GetType().Name}] visible={node is Node3D visible && visible.Visible}");
        }

        foreach (Node child in node.GetChildren())
        {
            DumpTree(child, depth + 1);
        }
    }

    private static Aabb ComputeLocalAabb(Node3D root)
    {
        var bounds = new Aabb();
        bool any = false;
        foreach (Node node in root.FindChildren("*", "MeshInstance3D", recursive: true, owned: false))
        {
            var mesh = (MeshInstance3D)node;
            Aabb local = mesh.GetAabb();
            Transform3D xform = root.GlobalTransform.AffineInverse() * mesh.GlobalTransform;
            Vector3[] corners = new Vector3[8];
            for (int i = 0; i < 8; i++)
            {
                corners[i] = xform * new Vector3(
                    (i & 1) == 0 ? local.Position.X : local.End.X,
                    (i & 2) == 0 ? local.Position.Y : local.End.Y,
                    (i & 4) == 0 ? local.Position.Z : local.End.Z);
            }

            foreach (Vector3 corner in corners)
            {
                if (!any)
                {
                    bounds = new Aabb(corner, Vector3.Zero);
                    any = true;
                }
                else
                {
                    bounds = bounds.Expand(corner);
                }
            }
        }

        return bounds;
    }

    private void ApplyView(ViewDefinition view)
    {
        _yawDeg = view.AzimuthDeg;
        _pitchDeg = view.ElevationDeg;
        SetDistance(_fitDistance);
        int index = Array.IndexOf(Views, view);
        if (index >= 0 && _viewList is not null)
        {
            _syncingLists = true;
            _viewList.Select(index);
            _syncingLists = false;
        }
    }

    private void SetDistance(float distance)
    {
        _distance = Mathf.Clamp(distance, 4.0f, 80.0f);
        if (!_cockpitMode)
        {
            _distanceSlider?.SetValueNoSignal(_distance);
            UpdateBottomHintLabel();
        }
    }

    private void UpdateCamera()
    {
        if (_cockpitMode && _aircraftRoot is not null)
        {
            string aircraftId = Aircraft[_aircraftIndex].Id;
            (float eyeX, float eyeY, float eyeZ) =
                SpitfireCockpitMotionModel.GetHeroPilotEyeDatum(aircraftId);
            Transform3D rootTransform = _aircraftRoot.GlobalTransform;
            Vector3 eyeWorld = rootTransform * new Vector3(eyeX, eyeY, eyeZ);
            Basis look = rootTransform.Basis.Rotated(rootTransform.Basis.Y, Mathf.DegToRad(_cockpitYawDeg));
            look = look.Rotated(look.X, Mathf.DegToRad(_cockpitPitchDeg));
            _camera.GlobalTransform = new Transform3D(look, eyeWorld);
            return;
        }

        float yaw = Mathf.DegToRad(_yawDeg);
        float pitch = Mathf.DegToRad(_pitchDeg);
        Vector3 target = new(_targetOffset.X, _targetHeight + _targetOffset.Y, _targetOffset.Z);
        Vector3 offset = new(
            Mathf.Sin(yaw) * Mathf.Cos(pitch),
            Mathf.Sin(pitch),
            Mathf.Cos(yaw) * Mathf.Cos(pitch));
        Vector3 desired = target + offset * _distance;
        desired.Y = Mathf.Max(desired.Y, 0.6f); // never sink below the apron
        _camera.GlobalPosition = desired;

        Vector3 viewDir = target - _camera.GlobalPosition;
        Vector3 upHint = Vector3.Up;
        if (viewDir.LengthSquared() > 1e-6f
            && Mathf.Abs(Vector3.Up.Dot(viewDir.Normalized())) > 0.95f)
        {
            upHint = Vector3.Forward;
        }

        _camera.LookAt(target, upHint);
    }

    private static string DefaultSnapshotPath() =>
        Path.Combine(
            ProjectSettings.GlobalizePath("user://gallery_snapshots"),
            $"snapshot_{DateTime.Now:yyyyMMdd_HHmmss}.png");

    private void SaveSnapshot(string path)
    {
        _ = SaveSnapshotAsync(path);
    }

    private async System.Threading.Tasks.Task SaveSnapshotAsync(string path)
    {
        if (!_keepUi)
        {
            _ui.Visible = false;
        }

        await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        Image image = GetViewport().GetTexture().GetImage();
        string directory = Path.GetDirectoryName(path) ?? ".";
        DirAccess.MakeDirRecursiveAbsolute(ProjectSettings.GlobalizePath(directory));
        Error error = image.SavePng(path);
        _ui.Visible = !_batchMode || _keepUi;
        if (error == Error.Ok)
        {
            GD.Print($"Gallery snapshot written to {path}");
            if (_status is not null)
            {
                _status.Text = LocalizationService.Tr("gallery.saved", path);
            }
        }
        else
        {
            GD.PushError($"Gallery snapshot failed: {error}");
        }
    }

    private async System.Threading.Tasks.Task RunBatchAsync()
    {
        // Hide any active scene-transition cover (Layer 128) immediately in scripted
        // snapshot mode so captures never grab the loading splash or fade-out frames.
        if (LoadingScreen.Instance is { } loading)
        {
            loading.Visible = false;
        }

        // Let the first frames render before grabbing pixels.
        await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

        try
        {
            if (_shotPath is not null)
            {
                if (_demoMode && _visual is not null)
                {
                    // Advance deterministically so motion-blur prop discs, dusk exhaust flames,
                    // control surfaces, and cooling flaps are fully settled before capture.
                    const double stepDt = 1.0 / 60.0;
                    _demoTimeSec = GalleryShowcaseModel.DefaultDemoCaptureTimeSec;
                    for (int s = 0; s < 12; s++)
                    {
                        _demoTimeSec += stepDt;
                        GalleryDemoState demo = GalleryShowcaseModel.EvaluateDemoState(
                            _demoTimeSec, _currentSpec.IsJet);
                        _visual.UpdateShowcaseExternal(
                            rpm: demo.Rpm,
                            flapPosition: _flapPosition,
                            gearPosition: _gearPosition,
                            elevator: demo.Elevator,
                            aileron: demo.Aileron,
                            rudder: demo.Rudder,
                            radiator: demo.Radiator,
                            throttle: demo.Throttle,
                            delta: stepDt);
                    }
                    // Step through startup cough smoke so clean dusk exhaust flames read clearly.
                    for (int s = 0; s < 240; s++)
                    {
                        _demoTimeSec += stepDt;
                        GalleryDemoState demo = GalleryShowcaseModel.EvaluateDemoState(
                            _demoTimeSec, _currentSpec.IsJet);
                        _visual.UpdateShowcaseExternal(
                            rpm: demo.Rpm,
                            flapPosition: _flapPosition,
                            gearPosition: _gearPosition,
                            elevator: demo.Elevator,
                            aileron: demo.Aileron,
                            rudder: demo.Rudder,
                            radiator: demo.Radiator,
                            throttle: demo.Throttle,
                            delta: stepDt);
                    }
                    // Land on the exact deterministic capture timestamp.
                    _demoTimeSec = GalleryShowcaseModel.DefaultDemoCaptureTimeSec;
                    GalleryDemoState finalDemo = GalleryShowcaseModel.EvaluateDemoState(
                        _demoTimeSec, _currentSpec.IsJet);
                    _visual.UpdateShowcaseExternal(
                        rpm: finalDemo.Rpm,
                        flapPosition: _flapPosition,
                        gearPosition: _gearPosition,
                        elevator: finalDemo.Elevator,
                        aileron: finalDemo.Aileron,
                        rudder: finalDemo.Rudder,
                        radiator: finalDemo.Radiator,
                        throttle: finalDemo.Throttle,
                        delta: stepDt);
                    UpdateCamera();
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                }
                else if (_forcedAileron is double stick && _visual is not null)
                {
                    // Control-surface review pose (--gallery-aileron): engine off, only
                    // the ailerons deflected, so hinge fit can be checked in-engine.
                    _visual.UpdateShowcaseExternal(
                        rpm: 0.0,
                        flapPosition: _flapPosition,
                        gearPosition: _gearPosition,
                        elevator: 0.0,
                        aileron: stick,
                        rudder: 0.0,
                        radiator: 0.0,
                        throttle: 0.0,
                        delta: 1.0 / 60.0);
                    UpdateCamera();
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                }
                else if (_cockpitMode && _visual is not null)
                {
                    _visual.SyncCockpitAtmosphere();
                    UpdateCamera();
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                }

                await SaveSnapshotAsync(_shotPath);
                return;
            }

            string directory = ProjectSettings.GlobalizePath(_shotAllDirectory!);
            DirAccess.MakeDirRecursiveAbsolute(directory);
            // `--gallery-aircraft <id>` limits the batch to one type, so a review
            // pass can refresh its own snapshots without rewriting every other
            // aircraft's (and without a long visible window).
            string? only = ReadOption("--gallery-aircraft");
            for (int aircraft = 0; aircraft < Aircraft.Length; aircraft++)
            {
                if (only is not null
                    && !string.Equals(Aircraft[aircraft].Id, only, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                SelectAircraft(aircraft, resetView: true);
                for (int view = 0; view < Views.Length; view++)
                {
                    ApplyView(Views[view]);
                    UpdateCamera();
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                    await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
                    string name = $"{Aircraft[aircraft].Id}_{Slug(Views[view].Name)}.png";
                    string path = Path.Combine(directory, name);
                    await SaveSnapshotAsync(path);
                }
            }
        }
        finally
        {
            GetTree().Quit();
        }
    }

    private static string Slug(string name) =>
        name.ToLowerInvariant().Replace(' ', '-').Replace('/', '-');

    private void BackToMenu()
    {
        LoadingScreen.Go("res://scenes/Launcher.tscn", LocalizationService.Tr("loading.returning_menu"));
    }

    private static string? ReadOption(string name)
    {
        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (args[i] == name)
            {
                return args[i + 1];
            }
        }

        return null;
    }

    /// <summary>Parses an <c>x,y,z</c> option (invariant culture, metres) or returns null.</summary>
    private static Vector3? ParseVector3Option(string name)
    {
        string? raw = ReadOption(name);
        if (raw is null)
        {
            return null;
        }

        string[] parts = raw.Split(',');
        if (parts.Length != 3)
        {
            return null;
        }

        var culture = System.Globalization.CultureInfo.InvariantCulture;
        var style = System.Globalization.NumberStyles.Float;
        return float.TryParse(parts[0], style, culture, out float x)
            && float.TryParse(parts[1], style, culture, out float y)
            && float.TryParse(parts[2], style, culture, out float z)
                ? new Vector3(x, y, z)
                : null;
    }

    private static bool HasFlag(string name)
    {
        foreach (string arg in OS.GetCmdlineUserArgs())
        {
            if (arg == name)
            {
                return true;
            }
        }

        return false;
    }
}
