using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.Game.World;

namespace IronSkies.Game.UI;

/// <summary>
/// Interactive isolated 3D aircraft preview widget for the Single Player Aircraft Setup dialog
/// (spec 0184). Renders the active <see cref="AircraftVisual"/> with live modular livery
/// (<see cref="AircraftLiverySelection"/>) and attached external ordnance (<see cref="StoreVisual"/>)
/// inside an <see cref="SubViewport"/> with its own studio-lit <see cref="World3D"/>.
/// Rendering pauses completely while hidden and is skipped in <c>--headless</c> sessions.
/// </summary>
public sealed partial class AircraftPreviewViewport : VBoxContainer
{
    private const float CameraFovDeg = 40.0f;
    private const float DefaultYawDeg = 142.0f;
    private const float DefaultPitchDeg = 13.0f;
    private const float TurntableDegPerSec = 12.0f;

    private PanelContainer _viewportFrame = null!;
    private SubViewportContainer _viewportContainer = null!;
    private SubViewport _viewport = null!;
    private Camera3D? _camera;
    private Node3D? _aircraftRoot;
    private AircraftVisual? _visual;
    private StoreVisual? _storeVisual;
    private Label _overlayHint = null!;
    private Button _viewFront34Btn = null!;
    private Button _viewSideBtn = null!;
    private Button _viewTopBtn = null!;
    private Button _viewRearBtn = null!;
    private Button _turntableBtn = null!;

    private bool _sceneBuilt;
    private bool _active;
    private bool _dragging;
    private bool _turntableEnabled;
    private string _currentAircraftId = "";
    private string _currentLoadoutName = "";
    private string _currentGunsightId = "";
    private AircraftLiverySelection _currentLivery = AircraftLiverySelection.Empty;
    private LoadoutDefinition? _pendingLoadout;
    private bool _hasPendingLoad;

    private float _yawDeg = DefaultYawDeg;
    private float _pitchDeg = DefaultPitchDeg;
    private float _distance = 14.0f;
    private float _fitDistance = 14.0f;
    private float _targetHeight = 1.5f;

    public AircraftPreviewViewport()
    {
        AddThemeConstantOverride("separation", 6);
        BuildControls();
    }

    private void BuildControls()
    {
        _viewportFrame = new PanelContainer
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(360.0f, 280.0f),
        };
        var frameStyle = new StyleBoxFlat
        {
            BgColor = new Color(0.05f, 0.07f, 0.09f, 0.96f),
            BorderColor = new Color(0.28f, 0.36f, 0.34f, 0.92f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            CornerRadiusTopLeft = 4,
            CornerRadiusTopRight = 4,
            CornerRadiusBottomLeft = 4,
            CornerRadiusBottomRight = 4,
            ContentMarginLeft = 2.0f,
            ContentMarginRight = 2.0f,
            ContentMarginTop = 2.0f,
            ContentMarginBottom = 2.0f,
        };
        _viewportFrame.AddThemeStyleboxOverride("panel", frameStyle);
        AddChild(_viewportFrame);

        var overlayRoot = new Control
        {
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            ClipContents = true,
        };
        _viewportFrame.AddChild(overlayRoot);

        _viewportContainer = new SubViewportContainer
        {
            Stretch = true,
            MouseFilter = MouseFilterEnum.Stop,
            FocusMode = FocusModeEnum.None,
        };
        _viewportContainer.SetAnchorsPreset(LayoutPreset.FullRect);
        _viewportContainer.GuiInput += OnViewportGuiInput;
        overlayRoot.AddChild(_viewportContainer);

        _viewport = new SubViewport
        {
            OwnWorld3D = true,
            TransparentBg = false,
            HandleInputLocally = false,
            Msaa3D = Viewport.Msaa.Msaa4X,
            RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled,
        };
        _viewportContainer.AddChild(_viewport);

        _overlayHint = new Label
        {
            Text = LocalizationService.Tr("single.aircraft_dialog.preview_hint"),
            MouseFilter = MouseFilterEnum.Ignore,
            HorizontalAlignment = HorizontalAlignment.Right,
            AnchorLeft = 0.0f,
            AnchorRight = 1.0f,
            AnchorTop = 1.0f,
            AnchorBottom = 1.0f,
            OffsetLeft = 8.0f,
            OffsetRight = -10.0f,
            OffsetTop = -24.0f,
            OffsetBottom = -6.0f,
        };
        _overlayHint.AddThemeFontSizeOverride("font_size", 11);
        _overlayHint.AddThemeColorOverride("font_color", new Color(0.92f, 0.95f, 0.94f, 0.85f));
        _overlayHint.AddThemeColorOverride("font_shadow_color", new Color(0.0f, 0.0f, 0.0f, 0.78f));
        overlayRoot.AddChild(_overlayHint);

        var controlsRow = new HBoxContainer();
        controlsRow.AddThemeConstantOverride("separation", 6);
        AddChild(controlsRow);

        _viewFront34Btn = CreateViewButton("single.aircraft_dialog.view_front34", () => ApplyViewPreset(DefaultYawDeg, DefaultPitchDeg));
        _viewSideBtn = CreateViewButton("single.aircraft_dialog.view_side", () => ApplyViewPreset(90.0f, 5.0f));
        _viewTopBtn = CreateViewButton("single.aircraft_dialog.view_top", () => ApplyViewPreset(180.0f, 82.0f));
        _viewRearBtn = CreateViewButton("single.aircraft_dialog.view_rear", () => ApplyViewPreset(35.0f, 20.0f));
        controlsRow.AddChild(_viewFront34Btn);
        controlsRow.AddChild(_viewSideBtn);
        controlsRow.AddChild(_viewTopBtn);
        controlsRow.AddChild(_viewRearBtn);

        _turntableBtn = new Button
        {
            Text = LocalizationService.Tr("single.aircraft_dialog.view_spin"),
            ToggleMode = true,
            ButtonPressed = false,
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        _turntableBtn.AddThemeFontSizeOverride("font_size", 12);
        _turntableBtn.Toggled += pressed => _turntableEnabled = pressed;
        controlsRow.AddChild(_turntableBtn);
    }

    private static Button CreateViewButton(string localeKey, Action onPressed)
    {
        var btn = new Button
        {
            Text = LocalizationService.Tr(localeKey),
            CustomMinimumSize = new Vector2(0.0f, 26.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        btn.AddThemeFontSizeOverride("font_size", 12);
        btn.Pressed += onPressed;
        return btn;
    }

    public void ApplyLocalizedTexts()
    {
        _overlayHint.Text = LocalizationService.Tr("single.aircraft_dialog.preview_hint");
        _viewFront34Btn.Text = LocalizationService.Tr("single.aircraft_dialog.view_front34");
        _viewSideBtn.Text = LocalizationService.Tr("single.aircraft_dialog.view_side");
        _viewTopBtn.Text = LocalizationService.Tr("single.aircraft_dialog.view_top");
        _viewRearBtn.Text = LocalizationService.Tr("single.aircraft_dialog.view_rear");
        _turntableBtn.Text = LocalizationService.Tr("single.aircraft_dialog.view_spin");
    }

    /// <summary>
    /// Enables or pauses 3D viewport rendering. While hidden, the viewport uses zero GPU work.
    /// </summary>
    public void SetPreviewActive(bool active)
    {
        _active = active;
        _dragging = false;

        if (string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase))
        {
            _viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;
            SetProcess(false);
            return;
        }

        if (!active)
        {
            _viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;
            SetProcess(false);
            return;
        }

        EnsureSceneBuilt();
        _viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Always;
        SetProcess(true);
        if (_hasPendingLoad)
        {
            _hasPendingLoad = false;
            ApplyAircraftInternal(_currentAircraftId, _currentLivery, _pendingLoadout, resetView: true);
        }
        else
        {
            UpdateCamera();
        }
    }

    public void ShowAircraft(
        string aircraftId,
        AircraftLiverySelection livery,
        LoadoutDefinition? loadout)
    {
        if (string.IsNullOrWhiteSpace(aircraftId))
        {
            return;
        }

        bool sameAircraft = string.Equals(_currentAircraftId, aircraftId, StringComparison.Ordinal);
        _currentAircraftId = aircraftId;
        _currentLivery = livery;
        _pendingLoadout = loadout;

        if (!_active || string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase))
        {
            _hasPendingLoad = true;
            return;
        }

        EnsureSceneBuilt();
        ApplyAircraftInternal(aircraftId, livery, loadout, resetView: !sameAircraft);
    }

    public void ApplyLivery(AircraftLiverySelection livery)
    {
        _currentLivery = livery;
        if (_visual is not null && IsInstanceValid(_visual))
        {
            _visual.ApplyLivery(livery);
        }
    }

    public void ApplyLoadout(LoadoutDefinition? loadout)
    {
        _pendingLoadout = loadout;
        if (!_active || _aircraftRoot is null || !IsInstanceValid(_aircraftRoot))
        {
            return;
        }

        RebuildStores(loadout);
    }

    public void ApplyGunsight(string? sightId)
    {
        _currentGunsightId = AircraftGunsightModel.SanitizeId(sightId);
        if (_visual is not null && IsInstanceValid(_visual))
        {
            _visual.ApplyGunsight(_currentGunsightId);
        }
    }

    public override void _Process(double delta)
    {
        if (!_active || !_sceneBuilt || _camera is null)
        {
            return;
        }

        if (_turntableEnabled && !_dragging)
        {
            _yawDeg = (_yawDeg + TurntableDegPerSec * (float)delta) % 360.0f;
            UpdateCamera();
        }
    }

    public override void _ExitTree()
    {
        _active = false;
        _dragging = false;
        if (_viewport is not null && IsInstanceValid(_viewport))
        {
            _viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;
        }
    }

    private void OnViewportGuiInput(InputEvent @event)
    {
        if (!_active || !_sceneBuilt)
        {
            return;
        }

        if (@event is InputEventMouseButton mb)
        {
            if (mb.ButtonIndex is MouseButton.Left or MouseButton.Right)
            {
                _dragging = mb.Pressed;
                if (mb.Pressed && _turntableEnabled)
                {
                    _turntableEnabled = false;
                    _turntableBtn.SetPressedNoSignal(false);
                }

                _viewportContainer.AcceptEvent();
                return;
            }

            if (mb.Pressed && mb.ButtonIndex == MouseButton.WheelUp)
            {
                SetDistance(_distance * 0.90f);
                _viewportContainer.AcceptEvent();
                return;
            }

            if (mb.Pressed && mb.ButtonIndex == MouseButton.WheelDown)
            {
                SetDistance(_distance * 1.11f);
                _viewportContainer.AcceptEvent();
                return;
            }
        }

        if (@event is InputEventMouseMotion mm && _dragging)
        {
            _yawDeg -= mm.Relative.X * 0.42f;
            _pitchDeg = Mathf.Clamp(_pitchDeg - mm.Relative.Y * 0.30f, -10.0f, 82.0f);
            UpdateCamera();
            _viewportContainer.AcceptEvent();
        }
    }

    private void ApplyViewPreset(float yawDeg, float pitchDeg)
    {
        _turntableEnabled = false;
        _turntableBtn.SetPressedNoSignal(false);
        _yawDeg = yawDeg;
        _pitchDeg = pitchDeg;
        SetDistance(_fitDistance);
    }

    private void SetDistance(float distance)
    {
        float minD = Mathf.Max(3.5f, _fitDistance * 0.45f);
        float maxD = Mathf.Min(75.0f, _fitDistance * 2.3f);
        _distance = Mathf.Clamp(distance, minD, maxD);
        UpdateCamera();
    }

    private void EnsureSceneBuilt()
    {
        if (_sceneBuilt)
        {
            return;
        }

        _sceneBuilt = true;
        SkyAtmosphereApplier.ResetToMidday();
        PhysicalAtmosphere.Start(legacy: true);
        AircraftVisual.SyncExteriorCanopyAtmosphere();

        var skyMaterial = new ProceduralSkyMaterial
        {
            SkyTopColor = new Color(0.18f, 0.34f, 0.58f),
            SkyHorizonColor = new Color(0.64f, 0.73f, 0.83f),
            GroundBottomColor = new Color(0.26f, 0.29f, 0.28f),
            GroundHorizonColor = new Color(0.45f, 0.49f, 0.52f),
            SunAngleMax = 28.0f,
            SunCurve = 0.14f,
        };

        var env = new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Sky,
            Sky = new Sky { SkyMaterial = skyMaterial },
            AmbientLightSource = Godot.Environment.AmbientSource.Sky,
            AmbientLightSkyContribution = 0.85f,
            AmbientLightEnergy = 1.15f,
            TonemapMode = Godot.Environment.ToneMapper.Aces,
            TonemapExposure = 1.0f,
            SsaoEnabled = false,
            FogEnabled = false,
        };
        _viewport.AddChild(new WorldEnvironment { Environment = env });

        // Front-3/4 key sun matching the default camera side (yaw 142 deg) so the fuselage,
        // markings, immatriculation and underwing ordnance are warmly sunlit while shadows fall behind.
        var sun = new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-36.0f, 112.0f, 0.0f),
            LightEnergy = 1.45f,
            LightColor = new Color(1.0f, 0.98f, 0.94f),
            ShadowEnabled = true,
            ShadowOpacity = 0.65f,
            DirectionalShadowMaxDistance = 65.0f,
        };
        _viewport.AddChild(sun);

        var fill = new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-22.0f, -68.0f, 0.0f),
            LightEnergy = 0.52f,
            LightColor = new Color(0.76f, 0.84f, 0.96f),
            ShadowEnabled = false,
        };
        _viewport.AddChild(fill);

        var groundDisc = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 350.0f,
                BottomRadius = 350.0f,
                Height = 0.5f,
                RadialSegments = 48,
            },
            Position = new Vector3(0.0f, -0.25f, 0.0f),
            MaterialOverride = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.18f, 0.21f, 0.16f),
                Roughness = 0.95f,
            },
        };
        _viewport.AddChild(groundDisc);

        var pad = new MeshInstance3D
        {
            Mesh = new CylinderMesh
            {
                TopRadius = 24.0f,
                BottomRadius = 24.0f,
                Height = GalleryShowcaseModel.PadTopElevationMeters,
                RadialSegments = 48,
            },
            Position = new Vector3(0.0f, GalleryShowcaseModel.PadTopElevationMeters * 0.5f, 0.0f),
            MaterialOverride = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.28f, 0.30f, 0.30f),
                Roughness = 0.88f,
            },
        };
        _viewport.AddChild(pad);

        _camera = new Camera3D
        {
            Fov = CameraFovDeg,
            Near = 0.1f,
            Far = 800.0f,
        };
        _viewport.AddChild(_camera);
        _camera.MakeCurrent();
    }

    private void ApplyAircraftInternal(
        string aircraftId,
        AircraftLiverySelection livery,
        LoadoutDefinition? loadout,
        bool resetView)
    {
        if (!resetView && _visual is not null && IsInstanceValid(_visual))
        {
            _visual.ApplyLivery(livery);
            string nextLoadoutName = loadout?.Name ?? "";
            if (!string.Equals(_currentLoadoutName, nextLoadoutName, StringComparison.Ordinal))
            {
                RebuildStores(loadout);
            }

            return;
        }

        if (_aircraftRoot is not null && IsInstanceValid(_aircraftRoot))
        {
            _aircraftRoot.QueueFree();
        }

        _aircraftRoot = null;
        _visual = null;
        _storeVisual = null;
        _currentLoadoutName = "";

        var root = new Node3D { Name = "PreviewAircraftRoot" };
        _viewport.AddChild(root);
        _aircraftRoot = root;

        var visual = new AircraftVisual();
        root.AddChild(visual);
        visual.Build(aircraftId);
        visual.SetIsPlayerAircraft(true);
        visual.UpdateExternal(0.0, 0.0, 1.0, 0.0);
        visual.ApplyLivery(livery);
        visual.ApplyGunsight(string.IsNullOrEmpty(_currentGunsightId)
            ? GameSettings.GetEffectiveGunsight(aircraftId)
            : _currentGunsightId);
        visual.ApplyOptionalLoadoutVisuals(loadout, loadout?.Name);
        _visual = visual;

        GalleryShowcaseModel.ParkedStance parked = default;
        string jsonPath = $"res://assets/aircraft/{aircraftId}/aircraft.json";
        if (FileAccess.FileExists(jsonPath))
        {
            try
            {
                parked = GalleryShowcaseModel.ResolveParkedStance(
                    AircraftLoader.Parse(FileAccess.GetFileAsString(jsonPath)));
            }
            catch (Exception error)
            {
                GD.PushWarning($"[aircraft-preview] Could not resolve parked stance for {aircraftId}: {error.Message}");
            }
        }

        Aabb bounds = ComputeLocalAabb(root);
        float baseGroundY;
        if (bounds.Size.LengthSquared() > 1e-6f)
        {
            baseGroundY = GalleryShowcaseModel.ComputeGroundedBaseY(bounds.Position.Y);
            _targetHeight = GalleryShowcaseModel.PadTopElevationMeters + bounds.Size.Y * 0.46f + 0.12f;
            float horizontal = Mathf.Max(bounds.Size.X, bounds.Size.Z);
            _fitDistance = Mathf.Clamp(horizontal * 1.24f, 7.2f, 54.0f);
        }
        else
        {
            baseGroundY = GalleryShowcaseModel.PadTopElevationMeters;
            _targetHeight = 1.5f;
            _fitDistance = 14.0f;
        }

        float seatedY = parked.PitchRad == 0.0f
            ? baseGroundY
            : GalleryShowcaseModel.ComputeGroundedBaseY(parked.WheelsY);
        root.Rotation = new Vector3(parked.PitchRad, 0.0f, 0.0f);
        root.Position = new Vector3(0.0f, seatedY, 0.0f);
        visual.UpdateGroundContactFlat(GalleryShowcaseModel.PadTopElevationMeters, 1.0);

        RebuildStores(loadout);

        _yawDeg = DefaultYawDeg;
        _pitchDeg = DefaultPitchDeg;
        _distance = _fitDistance;
        UpdateCamera();
    }

    private void RebuildStores(LoadoutDefinition? loadout)
    {
        if (_storeVisual is not null && IsInstanceValid(_storeVisual))
        {
            _storeVisual.QueueFree();
            _storeVisual = null;
        }

        _currentLoadoutName = loadout?.Name ?? "";
        _visual?.ApplyOptionalLoadoutVisuals(loadout, loadout?.Name);
        if (loadout is null || _aircraftRoot is null || !IsInstanceValid(_aircraftRoot))
        {
            return;
        }

        var stores = new StoreVisual { Name = "PreviewStores" };
        _aircraftRoot.AddChild(stores);
        stores.Build(loadout, StoreCatalog.Catalogue, _currentAircraftId);
        _storeVisual = stores;
    }

    private void UpdateCamera()
    {
        if (_camera is null || !IsInstanceValid(_camera))
        {
            return;
        }

        float yaw = Mathf.DegToRad(_yawDeg);
        float pitch = Mathf.DegToRad(_pitchDeg);
        Vector3 target = new(0.0f, _targetHeight, 0.0f);
        Vector3 offset = new(
            Mathf.Sin(yaw) * Mathf.Cos(pitch),
            Mathf.Sin(pitch),
            Mathf.Cos(yaw) * Mathf.Cos(pitch));
        Vector3 desired = target + offset * _distance;
        desired.Y = Mathf.Max(desired.Y, 0.55f);
        _camera.GlobalPosition = desired;

        Vector3 viewDir = target - desired;
        Vector3 upHint = viewDir.LengthSquared() > 1e-6f
            && Mathf.Abs(Vector3.Up.Dot(viewDir.Normalized())) > 0.95f
            ? Vector3.Forward
            : Vector3.Up;
        _camera.LookAt(target, upHint);
    }

    private static bool IsExcludedFromBounds(string nodeName) =>
        nodeName.StartsWith("PropDisc_", StringComparison.Ordinal)
        || nodeName.StartsWith("Needle", StringComparison.Ordinal)
        || nodeName is "CockpitInterior" or "FallbackFloor"
            or "WheelContactShadows" or "WheelGroundFx" or "SpitfireCombatFx"
            or "DamageDecals" or "BombBayVisual" or "PreviewStores"
            or "AircraftNavBulbs" or "AircraftNavHalos"
            or "ExhaustPlumes" or "ExhaustSmoke"
            or "PilotLod0" or "PilotLod1";

    private static Aabb ComputeLocalAabb(Node3D root)
    {
        var bounds = new Aabb();
        bool any = false;
        AccumulateVisibleLod0Bounds(root, Transform3D.Identity, isRoot: true, ref bounds, ref any);
        return bounds;
    }

    private static void AccumulateVisibleLod0Bounds(
        Node node,
        Transform3D parentXform,
        bool isRoot,
        ref Aabb bounds,
        ref bool any)
    {
        if (!isRoot)
        {
            if (node is Node3D n3 && !n3.Visible)
            {
                return;
            }

            if (IsExcludedFromBounds(node.Name.ToString()))
            {
                return;
            }
        }

        Transform3D currentXform = !isRoot && node is Node3D node3D
            ? parentXform * node3D.Transform
            : parentXform;

        if (node is MeshInstance3D mi
            && mi.VisibilityRangeBegin <= 1.0f
            && mi.Mesh is Mesh mesh)
        {
            Aabb local = mi.GetAabb();
            if (local.Size.LengthSquared() > 1e-8f)
            {
                for (int i = 0; i < 8; i++)
                {
                    Vector3 corner = currentXform * new Vector3(
                        (i & 1) == 0 ? local.Position.X : local.End.X,
                        (i & 2) == 0 ? local.Position.Y : local.End.Y,
                        (i & 4) == 0 ? local.Position.Z : local.End.Z);
                    if (!float.IsFinite(corner.X) || !float.IsFinite(corner.Y) || !float.IsFinite(corner.Z))
                    {
                        continue;
                    }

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
        }

        int childCount = node.GetChildCount();
        for (int i = 0; i < childCount; i++)
        {
            AccumulateVisibleLod0Bounds(node.GetChild(i), currentXform, isRoot: false, ref bounds, ref any);
        }
    }
}
