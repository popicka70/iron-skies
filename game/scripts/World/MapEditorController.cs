using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Runtime Godot map editor controller: elevated orbit/pan camera, heightfield cursor raycast,
/// batched <see cref="MultiMeshInstance3D"/> placed props, terrain-conforming ground decal quads,
/// <see cref="UiAccessibility"/>-styled HUD bar, and persistence via
/// <see cref="MapEditorModel"/> + <see cref="SessionWorldStore"/> or standalone JSON delta files.
/// Zero per-frame overhead when disabled.
/// </summary>
public sealed partial class MapEditorController : Node
{
    private const float OrbitPitchMinDeg = 14.0f;
    private const float OrbitPitchMaxDeg = 85.0f;
    private const float OrbitDistanceMinM = 18.0f;
    private const float OrbitDistanceMaxM = 900.0f;
    private const double RemovePickMinRadiusM = 12.0;

    private readonly MapEditorModel _model;
    private readonly Node3D _worldRoot;
    private readonly AirfieldStreamer _airfields;
    private readonly ITerrainSource _terrain;
    private readonly RenderOrigin _renderOrigin;
    private readonly Camera3D _camera;
    private readonly SessionPersistenceHost? _sessionPersistence;
    private readonly Func<uint> _tickProvider;
    private readonly string _deltaFilePath;

    private readonly Node3D _worldContainer;
    private readonly Dictionary<EditorPlaceableKind, MultiMeshInstance3D> _propBatches = new();
    private readonly MeshInstance3D _groundPatchesInstance;
    private readonly MeshInstance3D _cursorRingInstance;
    private readonly MeshInstance3D _cursorPreviewInstance;
    private readonly StandardMaterial3D _cursorRingMaterial;
    private readonly StandardMaterial3D _cursorPreviewMaterial;

    private readonly CanvasLayer _hudLayer;
    private PanelContainer _topPanel = null!;
    private PanelContainer _statusPanel = null!;
    private Button _placeBtn = null!;
    private Button _removeBtn = null!;
    private Button _paintBtn = null!;
    private OptionButton _paletteOption = null!;
    private Button _paramMinusBtn = null!;
    private Label _paramLabel = null!;
    private Button _paramPlusBtn = null!;
    private Button _undoBtn = null!;
    private Button _redoBtn = null!;
    private Button _saveBtn = null!;
    private Button _clearBtn = null!;
    private Label _statusLabel = null!;
    private readonly List<Control> _toolbarFocusChain = new();
    private bool _syncingUi;
    private bool _hudVisible = true;

    private bool _isEditing;
    private double _focusEast;
    private double _focusNorth;
    private double _focusElev;
    private float _orbitYawDeg = -32.0f;
    private float _orbitPitchDeg = 32.0f;
    private float _orbitDistanceM = 135.0f;

    private bool _hasHoverPoint;
    private double _hoverEast;
    private double _hoverNorth;
    private double _hoverElev;
    private bool _orbitDragging;
    private bool _panDragging;
    private string _statusMessage = "Ready";

    internal MapEditorController(
        string theatreId,
        Node3D worldRoot,
        AirfieldStreamer airfields,
        ITerrainSource terrain,
        RenderOrigin renderOrigin,
        Camera3D camera,
        SessionPersistenceHost? sessionPersistence,
        Func<uint> tickProvider,
        string? explicitDeltaPath)
    {
        Name = "MapEditor";
        _model = new MapEditorModel(theatreId);
        _worldRoot = worldRoot;
        _airfields = airfields;
        _terrain = terrain;
        _renderOrigin = renderOrigin;
        _camera = camera;
        _sessionPersistence = sessionPersistence;
        _tickProvider = tickProvider;
        _deltaFilePath = ResolveDeltaPath(theatreId, explicitDeltaPath);

        _worldContainer = new Node3D { Name = "MapEditorWorld" };
        _worldRoot.AddChild(_worldContainer);

        _groundPatchesInstance = new MeshInstance3D
        {
            Name = "EditorGroundPatches",
            MaterialOverride = MapEditorPropMeshes.GroundPatchMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        _worldContainer.AddChild(_groundPatchesInstance);

        _cursorRingMaterial = new StandardMaterial3D
        {
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            NoDepthTest = true,
            AlbedoColor = new Color(0.98f, 0.82f, 0.28f, 0.85f),
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
        };
        _cursorRingInstance = new MeshInstance3D
        {
            Name = "EditorCursorRing",
            Mesh = MapEditorPropMeshes.BuildRingMesh(1.0f, 0.045f),
            MaterialOverride = _cursorRingMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        _worldContainer.AddChild(_cursorRingInstance);

        _cursorPreviewMaterial = new StandardMaterial3D
        {
            ShadingMode = BaseMaterial3D.ShadingModeEnum.PerPixel,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
            AlbedoColor = new Color(0.55f, 0.88f, 0.98f, 0.50f),
            VertexColorUseAsAlbedo = false,
        };
        _cursorPreviewInstance = new MeshInstance3D
        {
            Name = "EditorCursorPreview",
            MaterialOverride = _cursorPreviewMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Visible = false,
        };
        _worldContainer.AddChild(_cursorPreviewInstance);

        _hudLayer = new CanvasLayer { Layer = 50, Visible = false };
        AddChild(_hudLayer);
        BuildHud();
        ApplyAccessibility();

        SetProcess(false);
        SetProcessUnhandledInput(false);
    }

    public override void _Ready()
    {
        UiAccessibility.WireHorizontalChain(_toolbarFocusChain, wrap: true);
    }

    public bool IsEditing => _isEditing;
    public MapEditorModel Model => _model;
    public string DeltaFilePath => _deltaFilePath;
    public double FocusEast => _focusEast;
    public double FocusNorth => _focusNorth;

    public static string DefaultDeltaPathForTheatre(string theatreId)
    {
        string safe = string.IsNullOrWhiteSpace(theatreId) ? "normandy-1944" : theatreId.Trim();
        return ProjectSettings.GlobalizePath($"user://map_deltas/{safe}.json");
    }

    public static string ResolveDeltaPath(string theatreId, string? explicitDeltaPath)
    {
        if (!string.IsNullOrWhiteSpace(explicitDeltaPath))
        {
            return ProjectSettings.GlobalizePath(explicitDeltaPath.Trim());
        }

        return DefaultDeltaPathForTheatre(theatreId);
    }

    public bool LoadPersistedDeltas(bool preferExplicitDeltaFile)
    {
        bool loaded = false;
        if (preferExplicitDeltaFile && File.Exists(_deltaFilePath))
        {
            if (_model.LoadDeltaFile(_deltaFilePath, out string? error))
            {
                loaded = true;
                if (_sessionPersistence is not null)
                {
                    _model.SaveAllToSession(_sessionPersistence.Store, _sessionPersistence.World, _tickProvider());
                }
            }
            else if (!string.IsNullOrEmpty(error))
            {
                GD.PushWarning($"[map-editor] {error}");
            }
        }
        else if (_sessionPersistence is not null)
        {
            int restored = _model.LoadFromSession(_sessionPersistence.World);
            loaded = restored > 0;
        }
        else if (File.Exists(_deltaFilePath))
        {
            if (_model.LoadDeltaFile(_deltaFilePath, out string? error))
            {
                loaded = true;
            }
            else if (!string.IsNullOrEmpty(error))
            {
                GD.PushWarning($"[map-editor] {error}");
            }
        }

        if (loaded)
        {
            RebuildAllVisuals();
            GD.Print(FormattableString.Invariant(
                $"[map-editor] loaded objects={_model.ObjectCount} patches={_model.GroundPatchCount} hash={_model.ComputeStateHash():X16}"));
        }

        return loaded;
    }

    public void SetEditing(
        bool enabled,
        double initialFocusEast,
        double initialFocusNorth,
        float yawDeg = -32.0f,
        float pitchDeg = 32.0f,
        float distanceM = 135.0f,
        bool preserveHover = false)
    {
        _isEditing = enabled;
        _hudLayer.Visible = enabled && _hudVisible;
        _cursorRingInstance.Visible = enabled;
        _cursorPreviewInstance.Visible = enabled && _model.ActiveTool == MapEditorTool.PlaceObject;

        SetProcess(enabled);
        SetProcessUnhandledInput(enabled);

        if (enabled)
        {
            _focusEast = initialFocusEast;
            _focusNorth = initialFocusNorth;
            _focusElev = VisualGroundHeightAt(_focusEast, _focusNorth);
            if (!preserveHover || !_hasHoverPoint)
            {
                _hoverEast = _focusEast;
                _hoverNorth = _focusNorth;
                _hoverElev = _focusElev;
                _hasHoverPoint = true;
            }
            _orbitYawDeg = yawDeg;
            _orbitPitchDeg = Mathf.Clamp(pitchDeg, OrbitPitchMinDeg, OrbitPitchMaxDeg);
            _orbitDistanceM = Mathf.Clamp(distanceM, OrbitDistanceMinM, OrbitDistanceMaxM);
            Input.MouseMode = Input.MouseModeEnum.Visible;
            SyncToolbarState();
            UpdateCameraTransform();
            UpdateCursorVisuals();
            UpdateStatusBar();
        }
        else
        {
            _orbitDragging = false;
            _panDragging = false;
        }
    }

    public void ApplyAccessibility()
    {
        AccessibilityPalette palette = GameSettings.CurrentPalette;
        Theme theme = UiAccessibility.BuildMenuTheme(
            GameSettings.ColorVision, GameSettings.UiTextScale, GameSettings.HudHighContrast);
        if (_topPanel is not null)
        {
            _topPanel.Theme = theme;
            _topPanel.AddThemeStyleboxOverride(
                "panel", UiAccessibility.CreatePanelStyle(palette, GameSettings.HudHighContrast, 12.0f, 8.0f));
        }

        if (_statusPanel is not null)
        {
            _statusPanel.Theme = theme;
            _statusPanel.AddThemeStyleboxOverride(
                "panel", UiAccessibility.CreateHudBackdropStyle(palette, GameSettings.HudHighContrast, 12.0f, 6.0f));
        }

        SyncToolbarState();
    }

    public double VisualGroundHeightAt(double east, double north) =>
        _airfields.VisualGroundHeightAt(east, north);

    public override void _Process(double delta)
    {
        if (!_isEditing)
        {
            return;
        }

        HandlePanInput(delta);
        UpdateCameraTransform();

        Vector2 mousePos = GetViewport().GetMousePosition();
        if (!IsPointerOverHud(mousePos)
            && RaycastGround(mousePos, out double hitE, out double hitN, out double hitElev))
        {
            _hasHoverPoint = true;
            _hoverEast = hitE;
            _hoverNorth = hitN;
            _hoverElev = hitElev;
        }

        UpdateCursorVisuals();
        UpdateStatusBar();
    }

    public override void _UnhandledInput(InputEvent @event)
    {
        if (!_isEditing)
        {
            return;
        }

        if (@event is InputEventKey key && key.Pressed && !key.Echo)
        {
            if (HandleKeyInput(key))
            {
                GetViewport().SetInputAsHandled();
                return;
            }
        }

        if (@event is InputEventMouseButton mb)
        {
            if (mb.ButtonIndex == MouseButton.Right)
            {
                _orbitDragging = mb.Pressed;
                Input.MouseMode = mb.Pressed
                    ? Input.MouseModeEnum.Captured
                    : Input.MouseModeEnum.Visible;
                GetViewport().SetInputAsHandled();
                return;
            }

            if (mb.ButtonIndex == MouseButton.Middle)
            {
                _panDragging = mb.Pressed;
                GetViewport().SetInputAsHandled();
                return;
            }

            if (!mb.Pressed)
            {
                return;
            }

            if (mb.ButtonIndex == MouseButton.WheelUp)
            {
                _orbitDistanceM = Mathf.Clamp(_orbitDistanceM * 0.88f, OrbitDistanceMinM, OrbitDistanceMaxM);
                UpdateCameraTransform();
                GetViewport().SetInputAsHandled();
                return;
            }

            if (mb.ButtonIndex == MouseButton.WheelDown)
            {
                _orbitDistanceM = Mathf.Clamp(_orbitDistanceM / 0.88f, OrbitDistanceMinM, OrbitDistanceMaxM);
                UpdateCameraTransform();
                GetViewport().SetInputAsHandled();
                return;
            }

            if (mb.ButtonIndex == MouseButton.Left && !IsPointerOverHud(mb.Position))
            {
                if (RaycastGround(mb.Position, out double hitE, out double hitN, out double hitElev))
                {
                    _hasHoverPoint = true;
                    _hoverEast = hitE;
                    _hoverNorth = hitN;
                    _hoverElev = hitElev;
                    ExecuteActiveToolAt(hitE, hitN, hitElev);
                    GetViewport().SetInputAsHandled();
                    return;
                }
            }
        }

        if (@event is InputEventMouseMotion motion)
        {
            if (_orbitDragging)
            {
                _orbitYawDeg = Mathf.Wrap(_orbitYawDeg - motion.Relative.X * 0.25f, -180.0f, 180.0f);
                _orbitPitchDeg = Mathf.Clamp(
                    _orbitPitchDeg + motion.Relative.Y * 0.22f, OrbitPitchMinDeg, OrbitPitchMaxDeg);
                UpdateCameraTransform();
                GetViewport().SetInputAsHandled();
                return;
            }

            if (_panDragging)
            {
                PanByScreenDelta(motion.Relative);
                UpdateCameraTransform();
                GetViewport().SetInputAsHandled();
            }
        }
    }

    public bool SaveDeltas(bool includeCheckpoint = true)
    {
        uint tick = _tickProvider();
        bool savedAny = false;

        if (_sessionPersistence is not null)
        {
            _model.SaveAllToSession(_sessionPersistence.Store, _sessionPersistence.World, tick);
            if (includeCheckpoint)
            {
                _sessionPersistence.Store.SaveCheckpoint(_sessionPersistence.World, tick: tick);
            }
            else
            {
                _sessionPersistence.Store.Journal.Flush();
            }

            savedAny = true;
        }

        if (!string.IsNullOrWhiteSpace(_deltaFilePath))
        {
            _model.SaveDeltaFile(_deltaFilePath);
            savedAny = true;
        }

        _model.MarkSaved();
        _statusMessage = $"Saved ({_model.ObjectCount} obj, {_model.GroundPatchCount} patches)";
        SyncToolbarState();
        UpdateStatusBar();
        GD.Print(FormattableString.Invariant(
            $"[map-editor] saved objects={_model.ObjectCount} patches={_model.GroundPatchCount} hash={_model.ComputeStateHash():X16}"));
        return savedAny;
    }

    public void FlushOnExit()
    {
        if (_model.IsDirty)
        {
            SaveDeltas(includeCheckpoint: false);
        }
    }

    public void RebuildAllVisuals()
    {
        RebuildObjectBatches();
        RebuildGroundPatches();
    }

    /// <summary>
    /// Seeds a realistic Normandy dispersal showcase (used exclusively for the
    /// <c>--map-editor-showcase</c> capture flag).
    /// </summary>
    internal void SeedShowcaseScene(double anchorEast, double anchorNorth)
    {
        _model.Clear();

        // Ground paint layers first (dispersal dirt track, gravel pad, concrete bay, scorch & shell crater)
        PaintAt(GroundBrushKind.Dirt, anchorEast - 4.0, anchorNorth + 4.0, 22.0, 0.88);
        PaintAt(GroundBrushKind.Gravel, anchorEast + 24.0, anchorNorth - 10.0, 15.0, 0.90);
        PaintAt(GroundBrushKind.Concrete, anchorEast - 22.0, anchorNorth - 16.0, 11.0, 0.92);
        PaintAt(GroundBrushKind.Scorch, anchorEast + 22.0, anchorNorth + 20.0, 11.0, 0.94);
        PaintAt(GroundBrushKind.Crater, anchorEast + 22.0, anchorNorth + 20.0, 8.5, 0.96);

        // Tactical 1944 props seated cleanly on open Normandy dispersal ground
        PlaceAt(EditorPlaceableKind.Revetment, anchorEast - 26.0, anchorNorth + 20.0, 105.0, 1.0);
        PlaceAt(EditorPlaceableKind.SandbagPit, anchorEast + 18.0, anchorNorth - 24.0, 35.0, 1.0);
        PlaceAt(EditorPlaceableKind.FuelDrums, anchorEast - 4.0, anchorNorth + 14.0, 22.0, 1.0);
        PlaceAt(EditorPlaceableKind.Bowser, anchorEast - 12.0, anchorNorth - 4.0, -40.0, 1.0);
        PlaceAt(EditorPlaceableKind.CrateStack, anchorEast + 6.0, anchorNorth - 8.0, 15.0, 1.0);
        PlaceAt(EditorPlaceableKind.Barricade, anchorEast + 24.0, anchorNorth - 6.0, 75.0, 1.0);
        PlaceAt(EditorPlaceableKind.MarkerPost, anchorEast + 14.0, anchorNorth + 8.0, 90.0, 1.0);
        PlaceAt(EditorPlaceableKind.TreeCluster, anchorEast - 46.0, anchorNorth + 36.0, 18.0, 1.0);

        _model.ActiveTool = MapEditorTool.PaintGround;
        _model.SelectedBrush = GroundBrushKind.Crater;
        _model.BrushRadiusMeters = 8.5;

        _focusEast = anchorEast + 2.0;
        _focusNorth = anchorNorth + 4.0;
        _focusElev = VisualGroundHeightAt(_focusEast, _focusNorth);
        _hoverEast = anchorEast + 22.0;
        _hoverNorth = anchorNorth + 20.0;
        _hoverElev = VisualGroundHeightAt(_hoverEast, _hoverNorth);
        _hasHoverPoint = true;
        _orbitYawDeg = -34.0f;
        _orbitPitchDeg = 28.0f;
        _orbitDistanceM = 86.0f;

        RebuildAllVisuals();
        UpdateCameraTransform();
        UpdateCursorVisuals();
        SyncToolbarState();
        _statusMessage = "Normandy dispersal ready";
        UpdateStatusBar();
    }

    /// <summary>
    /// Runs an automated headless E2E persistence check verifying place, remove, ground paint,
    /// undo/redo, JSON delta file save/reload, and <see cref="SessionWorldStore"/> cold restart.
    /// </summary>
    internal bool RunSmokeVerification(string? explicitDeltaPath, string? explicitSessionDbDir)
    {
        string tempRoot = Path.Combine(
            Path.GetTempPath(),
            "iron-skies-map-editor-smoke",
            Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(tempRoot);

        bool cleanupDelta = string.IsNullOrWhiteSpace(explicitDeltaPath);
        bool cleanupSession = string.IsNullOrWhiteSpace(explicitSessionDbDir);
        string deltaPath = !cleanupDelta
            ? ProjectSettings.GlobalizePath(explicitDeltaPath!)
            : Path.Combine(tempRoot, "normandy-smoke.json");
        string sessionDir = !cleanupSession
            ? ProjectSettings.GlobalizePath(explicitSessionDbDir!)
            : Path.Combine(tempRoot, "session-db");

        try
        {
            double anchorE = Airfield.East - 80.0;
            double anchorN = Airfield.North - 60.0;

            var model = new MapEditorModel(_model.TheatreId);
            model.PlaceObject(
                EditorPlaceableKind.Revetment, anchorE, anchorN,
                VisualGroundHeightAt(anchorE, anchorN), 90.0, 1.0);
            MapEditorPlacedObject tempProp = model.PlaceObject(
                EditorPlaceableKind.FuelDrums, anchorE + 14.0, anchorN + 4.0,
                VisualGroundHeightAt(anchorE + 14.0, anchorN + 4.0), 15.0, 1.0);
            model.PlaceObject(
                EditorPlaceableKind.SandbagPit, anchorE + 26.0, anchorN - 12.0,
                VisualGroundHeightAt(anchorE + 26.0, anchorN - 12.0), 45.0, 1.15);
            model.PaintGround(
                GroundBrushKind.Dirt, anchorE + 6.0, anchorN + 2.0,
                VisualGroundHeightAt(anchorE + 6.0, anchorN + 2.0), 14.0, 0.85);
            model.PaintGround(
                GroundBrushKind.Crater, anchorE + 20.0, anchorN + 12.0,
                VisualGroundHeightAt(anchorE + 20.0, anchorN + 12.0), 7.5, 0.95);

            // Exercise undo -> redo -> spatial remove
            if (!model.Undo() || !model.Redo())
            {
                GD.PushError("[map-editor-smoke] FAIL undo/redo parity failed");
                return false;
            }

            if (!model.TryRemoveNearestObject(anchorE + 14.0, anchorN + 4.0, 6.0, out MapEditorPlacedObject removed)
                || removed.Id != tempProp.Id)
            {
                GD.PushError("[map-editor-smoke] FAIL spatial nearest remove mismatch");
                return false;
            }

            ulong expectedHash = model.ComputeStateHash();
            int expectedObjects = model.ObjectCount;
            int expectedPatches = model.GroundPatchCount;

            // 1. Standalone JSON delta file save + cold reload
            model.SaveDeltaFile(deltaPath);
            var reloadedJson = new MapEditorModel();
            if (!reloadedJson.LoadDeltaFile(deltaPath, out string? jsonErr))
            {
                GD.PushError($"[map-editor-smoke] FAIL JSON reload: {jsonErr}");
                return false;
            }

            if (reloadedJson.ComputeStateHash() != expectedHash
                || reloadedJson.ObjectCount != expectedObjects
                || reloadedJson.GroundPatchCount != expectedPatches)
            {
                GD.PushError("[map-editor-smoke] FAIL JSON reload hash/count mismatch");
                return false;
            }

            // 2. SessionWorldStore save + cold restart
            using (var store = new SessionWorldStore(sessionDir))
            {
                SessionWorldSnapshot world = store.LoadOrCreateWorld("map-editor-smoke", _model.TheatreId, out _);
                model.SaveAllToSession(store, world, tick: 10u);
                store.SaveCheckpoint(world, tick: 10u);
            }

            using (var reopened = new SessionWorldStore(sessionDir))
            {
                SessionWorldSnapshot world = reopened.LoadOrCreateWorld("map-editor-smoke", _model.TheatreId, out _);
                var reloadedDb = new MapEditorModel();
                reloadedDb.LoadFromSession(world);
                if (reloadedDb.ComputeStateHash() != expectedHash
                    || reloadedDb.ObjectCount != expectedObjects
                    || reloadedDb.GroundPatchCount != expectedPatches)
                {
                    GD.PushError("[map-editor-smoke] FAIL SessionWorldStore cold reload mismatch");
                    return false;
                }
            }

            // Also apply to active visuals so runtime rendering paths are exercised headless.
            _model.LoadDeltaFile(deltaPath, out _);
            RebuildAllVisuals();

            GD.Print(FormattableString.Invariant(
                $"[map-editor-smoke] PASS objects={expectedObjects} patches={expectedPatches} hash={expectedHash:X16}"));
            return true;
        }
        finally
        {
            if (cleanupDelta || cleanupSession)
            {
                try
                {
                    if (Directory.Exists(tempRoot))
                    {
                        Directory.Delete(tempRoot, recursive: true);
                    }
                }
                catch
                {
                    // Best-effort cleanup of temp smoke files.
                }
            }
        }
    }

    private void PlaceAt(EditorPlaceableKind kind, double east, double north, double yawDeg, double scale)
    {
        double elev = VisualGroundHeightAt(east, north);
        _model.PlaceObject(kind, east, north, elev, yawDeg, scale);
    }

    private void PaintAt(GroundBrushKind brush, double east, double north, double radiusM, double opacity)
    {
        double elev = VisualGroundHeightAt(east, north);
        _model.PaintGround(brush, east, north, elev, radiusM, opacity);
    }

    private void ExecuteActiveToolAt(double east, double north, double elev)
    {
        switch (_model.ActiveTool)
        {
            case MapEditorTool.PlaceObject:
            {
                MapEditorPlacedObject obj = _model.PlaceObject(
                    _model.SelectedKind, east, north, elev, _model.BrushYawDeg, _model.BrushScale);
                SyncSessionMutation(new MapEditorDeltaMutation(true, false, false, obj, default));
                RebuildObjectBatches();
                _statusMessage = $"Placed {MapEditorModel.DisplayName(obj.Kind)} #{obj.Id & 0xFFFF}";
                break;
            }

            case MapEditorTool.RemoveObject:
            {
                double pickRadius = System.Math.Max(
                    RemovePickMinRadiusM,
                    MapEditorModel.DefaultFootprintRadius(_model.SelectedKind));
                if (_model.TryRemoveNearestObject(east, north, pickRadius, out MapEditorPlacedObject removedObj))
                {
                    SyncSessionMutation(new MapEditorDeltaMutation(true, false, true, removedObj, default));
                    RebuildObjectBatches();
                    _statusMessage = $"Removed {MapEditorModel.DisplayName(removedObj.Kind)} #{removedObj.Id & 0xFFFF}";
                }
                else if (_model.TryRemoveNearestGroundPatch(east, north, _model.BrushRadiusMeters, out MapEditorGroundPatch removedPatch))
                {
                    SyncSessionMutation(new MapEditorDeltaMutation(true, true, true, default, removedPatch));
                    RebuildGroundPatches();
                    _statusMessage = $"Removed {MapEditorModel.DisplayName(removedPatch.BrushKind)} patch";
                }
                else
                {
                    _statusMessage = "Nothing within pick radius";
                }
                break;
            }

            case MapEditorTool.PaintGround:
            {
                MapEditorGroundPatch patch = _model.PaintGround(
                    _model.SelectedBrush, east, north, elev, _model.BrushRadiusMeters, _model.BrushOpacity);
                SyncSessionMutation(new MapEditorDeltaMutation(true, true, false, default, patch));
                RebuildGroundPatches();
                _statusMessage = $"Painted {MapEditorModel.DisplayName(patch.BrushKind)} (r={patch.RadiusMeters:F0} m)";
                break;
            }
        }

        SyncToolbarState();
        UpdateCursorVisuals();
        UpdateStatusBar();
    }

    private void PerformUndo()
    {
        if (!_model.Undo(out MapEditorDeltaMutation mutation))
        {
            _statusMessage = "Nothing to undo";
            UpdateStatusBar();
            return;
        }

        SyncSessionMutation(in mutation);
        if (mutation.IsGroundPatch)
        {
            RebuildGroundPatches();
        }
        else
        {
            RebuildObjectBatches();
        }

        _statusMessage = "Undo";
        SyncToolbarState();
        UpdateStatusBar();
    }

    private void PerformRedo()
    {
        if (!_model.Redo(out MapEditorDeltaMutation mutation))
        {
            _statusMessage = "Nothing to redo";
            UpdateStatusBar();
            return;
        }

        SyncSessionMutation(in mutation);
        if (mutation.IsGroundPatch)
        {
            RebuildGroundPatches();
        }
        else
        {
            RebuildObjectBatches();
        }

        _statusMessage = "Redo";
        SyncToolbarState();
        UpdateStatusBar();
    }

    private void PerformClear()
    {
        if (_model.ObjectCount == 0 && _model.GroundPatchCount == 0)
        {
            return;
        }

        _model.Clear();
        if (_sessionPersistence is not null)
        {
            _model.SaveAllToSession(_sessionPersistence.Store, _sessionPersistence.World, _tickProvider());
        }

        RebuildAllVisuals();
        _statusMessage = "Cleared all edits";
        SyncToolbarState();
        UpdateStatusBar();
    }

    private void SyncSessionMutation(in MapEditorDeltaMutation mutation)
    {
        if (_sessionPersistence is not null)
        {
            MapEditorModel.SyncMutationToSession(
                _sessionPersistence.Store,
                _sessionPersistence.World,
                in mutation,
                _tickProvider());
        }
    }

    private void RebuildObjectBatches()
    {
        foreach (MultiMeshInstance3D batch in _propBatches.Values)
        {
            batch.QueueFree();
        }
        _propBatches.Clear();

        int count = _model.ObjectCount;
        if (count == 0)
        {
            return;
        }

        var grouped = new Dictionary<EditorPlaceableKind, List<Transform3D>>(8);
        for (int i = 0; i < count; i++)
        {
            MapEditorPlacedObject obj = _model.GetObject(i);
            if (!grouped.TryGetValue(obj.Kind, out List<Transform3D>? list))
            {
                list = new List<Transform3D>(8);
                grouped[obj.Kind] = list;
            }

            list.Add(BuildObjectTransform(in obj));
        }

        ShaderMaterial material = MapEditorPropMeshes.PropMaterial;
        foreach (KeyValuePair<EditorPlaceableKind, List<Transform3D>> pair in grouped)
        {
            EditorPlaceableKind kind = pair.Key;
            List<Transform3D> transforms = pair.Value;
            ArrayMesh mesh = MapEditorPropMeshes.GetPropMesh(kind);
            var multi = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                InstanceCount = transforms.Count,
                Mesh = mesh,
            };
            for (int i = 0; i < transforms.Count; i++)
            {
                multi.SetInstanceTransform(i, transforms[i]);
            }

            var instance = new MultiMeshInstance3D
            {
                Name = $"EditorProps_{kind}",
                Multimesh = multi,
                MaterialOverride = material,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
                VisibilityRangeEnd = MapEditorPropMeshes.VisibilityRangeEndFor(kind),
            };
            _worldContainer.AddChild(instance);
            _propBatches[kind] = instance;
        }
    }

    private void RebuildGroundPatches()
    {
        _groundPatchesInstance.Mesh = MapEditorPropMeshes.BuildGroundPatchesMesh(
            _model, VisualGroundHeightAt, _renderOrigin.Globe);
    }

    private Transform3D BuildObjectTransform(in MapEditorPlacedObject obj)
    {
        double hCenter = VisualGroundHeightAt(obj.EastMeters, obj.NorthMeters);
        const double ProbeStep = 1.5;
        double hE = VisualGroundHeightAt(obj.EastMeters + ProbeStep, obj.NorthMeters);
        double hW = VisualGroundHeightAt(obj.EastMeters - ProbeStep, obj.NorthMeters);
        double hN = VisualGroundHeightAt(obj.EastMeters, obj.NorthMeters + ProbeStep);
        double hS = VisualGroundHeightAt(obj.EastMeters, obj.NorthMeters - ProbeStep);

        Vector3 up = new Vector3(
            (float)((hW - hE) / (2.0 * ProbeStep)),
            1.0f,
            (float)((hN - hS) / (2.0 * ProbeStep))).Normalized();

        // Clamp tilt to ~22 degrees so tall structures remain realistic on steep slopes.
        if (up.Y < 0.927f)
        {
            up = new Vector3(up.X * 0.45f, 0.927f, up.Z * 0.45f).Normalized();
        }

        float yawRad = Mathf.DegToRad((float)obj.YawDeg);
        Vector3 flatFwd = new(-Mathf.Sin(yawRad), 0.0f, -Mathf.Cos(yawRad));
        Vector3 fwd = (flatFwd - up * flatFwd.Dot(up)).Normalized();
        Vector3 right = fwd.Cross(up).Normalized();
        Vector3 back = -fwd;
        float s = (float)obj.Scale;
        var basis = new Basis(right * s, up * s, back * s);

        if (_renderOrigin.Globe is { } globe)
        {
            var pos = new Vec3(obj.EastMeters, obj.NorthMeters, hCenter);
            return new Transform3D(globe.Orientation(pos, basis), globe.Position(pos));
        }

        var origin = new Vector3((float)obj.EastMeters, (float)hCenter, (float)-obj.NorthMeters);
        return new Transform3D(basis, origin);
    }

    private bool RaycastGround(
        Vector2 screenPos,
        out double hitEast,
        out double hitNorth,
        out double hitElev)
    {
        hitEast = 0.0;
        hitNorth = 0.0;
        hitElev = 0.0;

        Vector3 rayOrigin = _camera.ProjectRayOrigin(screenPos);
        Vector3 rayDir = _camera.ProjectRayNormal(screenPos);
        if (rayDir.LengthSquared() < 1e-6f)
        {
            return false;
        }

        const double MaxDist = 3600.0;
        const double StepDist = 8.0;
        double prevT = 0.0;
        bool foundBracket = false;

        for (double t = 0.0; t <= MaxDist; t += StepDist)
        {
            Vector3 p = rayOrigin + rayDir * (float)t;
            double e = _renderOrigin.AbsoluteEast(p.X);
            double n = _renderOrigin.AbsoluteNorth(p.Z);
            double groundY = VisualGroundHeightAt(e, n);
            if (p.Y <= groundY)
            {
                double lo = prevT;
                double hi = t;
                for (int it = 0; it < 12; it++)
                {
                    double mid = 0.5 * (lo + hi);
                    Vector3 pm = rayOrigin + rayDir * (float)mid;
                    double me = _renderOrigin.AbsoluteEast(pm.X);
                    double mn = _renderOrigin.AbsoluteNorth(pm.Z);
                    if (pm.Y <= VisualGroundHeightAt(me, mn))
                    {
                        hi = mid;
                    }
                    else
                    {
                        lo = mid;
                    }
                }

                Vector3 hit = rayOrigin + rayDir * (float)hi;
                hitEast = _renderOrigin.AbsoluteEast(hit.X);
                hitNorth = _renderOrigin.AbsoluteNorth(hit.Z);
                hitElev = VisualGroundHeightAt(hitEast, hitNorth);
                foundBracket = true;
                break;
            }

            prevT = t;
        }

        return foundBracket;
    }

    private void HandlePanInput(double delta)
    {
        float forward = 0.0f;
        float strafe = 0.0f;
        if (Input.IsKeyPressed(Key.W) || Input.IsKeyPressed(Key.Up)) forward += 1.0f;
        if (Input.IsKeyPressed(Key.S) || Input.IsKeyPressed(Key.Down)) forward -= 1.0f;
        if (Input.IsKeyPressed(Key.D) || Input.IsKeyPressed(Key.Right)) strafe += 1.0f;
        if (Input.IsKeyPressed(Key.A) || Input.IsKeyPressed(Key.Left)) strafe -= 1.0f;

        if (forward == 0.0f && strafe == 0.0f)
        {
            return;
        }

        float yawRad = Mathf.DegToRad(_orbitYawDeg);
        double fwdE = -Mathf.Sin(yawRad);
        double fwdN = Mathf.Cos(yawRad);
        double rightE = Mathf.Cos(yawRad);
        double rightN = Mathf.Sin(yawRad);

        double speed = System.Math.Clamp(_orbitDistanceM * 0.95, 25.0, 450.0);
        if (Input.IsKeyPressed(Key.Shift))
        {
            speed *= 2.2;
        }

        _focusEast += (fwdE * forward + rightE * strafe) * speed * delta;
        _focusNorth += (fwdN * forward + rightN * strafe) * speed * delta;
        _focusElev = VisualGroundHeightAt(_focusEast, _focusNorth);
    }

    private void PanByScreenDelta(Vector2 rel)
    {
        float yawRad = Mathf.DegToRad(_orbitYawDeg);
        double fwdE = -Mathf.Sin(yawRad);
        double fwdN = Mathf.Cos(yawRad);
        double rightE = Mathf.Cos(yawRad);
        double rightN = Mathf.Sin(yawRad);

        double scale = _orbitDistanceM * 0.0022;
        _focusEast += (-rightE * rel.X + fwdE * rel.Y) * scale;
        _focusNorth += (-rightN * rel.X + fwdN * rel.Y) * scale;
        _focusElev = VisualGroundHeightAt(_focusEast, _focusNorth);
    }

    private void UpdateCameraTransform()
    {
        float yawRad = Mathf.DegToRad(_orbitYawDeg);
        float pitchRad = Mathf.DegToRad(_orbitPitchDeg);

        Vector3 target = new(
            (float)(_focusEast - _renderOrigin.East),
            (float)_focusElev,
            (float)-(_focusNorth - _renderOrigin.North));

        Vector3 offset = new(
            Mathf.Sin(yawRad) * Mathf.Cos(pitchRad),
            Mathf.Sin(pitchRad),
            Mathf.Cos(yawRad) * Mathf.Cos(pitchRad));

        Vector3 camPos = target + offset * _orbitDistanceM;
        double groundUnderCam = VisualGroundHeightAt(
            _renderOrigin.AbsoluteEast(camPos.X),
            _renderOrigin.AbsoluteNorth(camPos.Z));
        camPos.Y = Mathf.Max(camPos.Y, (float)groundUnderCam + 2.5f);

        _camera.Near = 0.8f;
        _camera.Fov = 62.0f;
        _camera.GlobalPosition = camPos;
        _camera.LookAt(target, Vector3.Up);
    }

    private void UpdateCursorVisuals()
    {
        if (!_isEditing || !_hasHoverPoint)
        {
            _cursorRingInstance.Visible = false;
            _cursorPreviewInstance.Visible = false;
            return;
        }

        AccessibilityPalette palette = GameSettings.CurrentPalette;
        _cursorRingInstance.Visible = true;

        float ringRadius;
        Color ringColor;
        if (_model.ActiveTool == MapEditorTool.PaintGround)
        {
            ringRadius = (float)_model.BrushRadiusMeters;
            ringColor = UiAccessibility.ToColor(palette.Accent, 0.90f);
        }
        else if (_model.ActiveTool == MapEditorTool.RemoveObject)
        {
            double pickRadius = System.Math.Max(
                RemovePickMinRadiusM,
                MapEditorModel.DefaultFootprintRadius(_model.SelectedKind));
            int nearestIdx = _model.FindNearestObject(_hoverEast, _hoverNorth, pickRadius, out MapEditorPlacedObject target);
            if (nearestIdx >= 0)
            {
                ringRadius = (float)MapEditorModel.DefaultFootprintRadius(target.Kind);
                ringColor = UiAccessibility.ToColor(palette.Danger, 0.95f);
                _cursorRingInstance.Transform = new Transform3D(
                    new Basis(Vector3.Right * ringRadius, Vector3.Up, Vector3.Back * ringRadius),
                    new Vector3((float)target.EastMeters, (float)(target.ElevMeters + 0.14), (float)-target.NorthMeters));
                _cursorRingMaterial.AlbedoColor = ringColor;
                _cursorPreviewInstance.Visible = false;
                return;
            }

            ringRadius = (float)pickRadius;
            ringColor = UiAccessibility.ToColor(palette.Caution, 0.85f);
        }
        else
        {
            ringRadius = (float)MapEditorModel.DefaultFootprintRadius(_model.SelectedKind);
            ringColor = UiAccessibility.ToColor(palette.Friendly, 0.88f);
        }

        _cursorRingMaterial.AlbedoColor = ringColor;
        _cursorRingInstance.Transform = new Transform3D(
            new Basis(Vector3.Right * ringRadius, Vector3.Up, Vector3.Back * ringRadius),
            new Vector3((float)_hoverEast, (float)(_hoverElev + 0.14), (float)-_hoverNorth));

        if (_model.ActiveTool == MapEditorTool.PlaceObject)
        {
            _cursorPreviewInstance.Visible = true;
            _cursorPreviewInstance.Mesh = MapEditorPropMeshes.GetPropMesh(_model.SelectedKind);
            var previewObj = new MapEditorPlacedObject(
                0UL,
                _model.SelectedKind,
                _hoverEast,
                _hoverNorth,
                _hoverElev,
                _model.BrushYawDeg,
                _model.BrushScale);
            _cursorPreviewInstance.Transform = BuildObjectTransform(in previewObj);
        }
        else
        {
            _cursorPreviewInstance.Visible = false;
        }
    }

    private bool HandleKeyInput(InputEventKey key)
    {
        if (key.CtrlPressed && key.Keycode == Key.Z)
        {
            if (key.ShiftPressed)
            {
                PerformRedo();
            }
            else
            {
                PerformUndo();
            }
            return true;
        }

        if (key.CtrlPressed && key.Keycode == Key.Y)
        {
            PerformRedo();
            return true;
        }

        if (key.CtrlPressed && key.Keycode == Key.S)
        {
            SaveDeltas(includeCheckpoint: true);
            return true;
        }

        switch (key.Keycode)
        {
            case Key.Key1:
                SelectTool(MapEditorTool.PlaceObject);
                return true;
            case Key.Key2:
                SelectTool(MapEditorTool.RemoveObject);
                return true;
            case Key.Key3:
                SelectTool(MapEditorTool.PaintGround);
                return true;
            case Key.Q:
            case Key.Bracketleft:
                AdjustPrimaryParam(-1);
                return true;
            case Key.E:
            case Key.Bracketright:
                AdjustPrimaryParam(+1);
                return true;
            case Key.Tab:
            case Key.Period:
                CyclePalette(+1);
                return true;
            case Key.Comma:
                CyclePalette(-1);
                return true;
            case Key.H:
                _hudVisible = !_hudVisible;
                _hudLayer.Visible = _isEditing && _hudVisible;
                return true;
            default:
                return false;
        }
    }

    private void SelectTool(MapEditorTool tool)
    {
        _model.ActiveTool = tool;
        _statusMessage = $"Tool: {MapEditorModel.DisplayName(tool)}";
        SyncToolbarState();
        UpdateCursorVisuals();
        UpdateStatusBar();
    }

    private void AdjustPrimaryParam(int direction)
    {
        if (_model.ActiveTool == MapEditorTool.PaintGround)
        {
            _model.BrushRadiusMeters = MapEditorModel.ClampBrushRadius(_model.BrushRadiusMeters + direction * 2.0);
            _statusMessage = $"Brush radius {_model.BrushRadiusMeters:F0} m";
        }
        else
        {
            _model.BrushYawDeg = MapEditorModel.NormalizeYawDeg(_model.BrushYawDeg + direction * 15.0);
            _statusMessage = $"Yaw {_model.BrushYawDeg:F0}°";
        }

        SyncToolbarState();
        UpdateCursorVisuals();
        UpdateStatusBar();
    }

    private void CyclePalette(int delta)
    {
        if (_model.ActiveTool == MapEditorTool.PaintGround)
        {
            const int Count = 6;
            int next = (((int)_model.SelectedBrush + delta) % Count + Count) % Count;
            _model.SelectedBrush = (GroundBrushKind)next;
            _statusMessage = LocalizationService.Tr("map_editor.status.brush", LocalizedBrushName(_model.SelectedBrush));
        }
        else
        {
            const int Count = (int)EditorPlaceableKind.Flak88 + 1;
            int next = (((int)_model.SelectedKind + delta) % Count + Count) % Count;
            _model.SelectedKind = (EditorPlaceableKind)next;
            _statusMessage = LocalizationService.Tr("map_editor.status.object", LocalizedPlaceableName(_model.SelectedKind));
        }

        SyncToolbarState();
        UpdateCursorVisuals();
        UpdateStatusBar();
    }

    private bool IsPointerOverHud(Vector2 screenPos)
    {
        if (!_hudLayer.Visible)
        {
            return false;
        }

        if (_topPanel.Visible && _topPanel.GetGlobalRect().HasPoint(screenPos))
        {
            return true;
        }

        if (_statusPanel.Visible && _statusPanel.GetGlobalRect().HasPoint(screenPos))
        {
            return true;
        }

        return false;
    }

    private void BuildHud()
    {
        _topPanel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorRight = 0.5f,
            AnchorTop = 0.0f,
            AnchorBottom = 0.0f,
            OffsetLeft = -540.0f,
            OffsetTop = 12.0f,
            OffsetRight = 540.0f,
            OffsetBottom = 64.0f,
            MouseFilter = Control.MouseFilterEnum.Stop,
        };
        _hudLayer.AddChild(_topPanel);

        var row = new HBoxContainer();
        row.AddThemeConstantOverride("separation", 6);
        _topPanel.AddChild(row);

        _placeBtn = AddToolbarButton(row, LocalizationService.Tr("map_editor.tool.place"), () => SelectTool(MapEditorTool.PlaceObject));
        _removeBtn = AddToolbarButton(row, LocalizationService.Tr("map_editor.tool.remove"), () => SelectTool(MapEditorTool.RemoveObject));
        _paintBtn = AddToolbarButton(row, LocalizationService.Tr("map_editor.tool.paint"), () => SelectTool(MapEditorTool.PaintGround));

        _paletteOption = new OptionButton
        {
            CustomMinimumSize = new Vector2(180.0f, 32.0f),
        };
        _paletteOption.ItemSelected += OnPaletteSelected;
        row.AddChild(_paletteOption);
        _toolbarFocusChain.Add(_paletteOption);

        _paramMinusBtn = AddToolbarButton(row, "-", () => AdjustPrimaryParam(-1), minWidth: 32.0f);
        _paramLabel = new Label
        {
            Text = LocalizationService.Tr("map_editor.param.yaw", "0"),
            CustomMinimumSize = new Vector2(88.0f, 0.0f),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
        };
        row.AddChild(_paramLabel);
        _paramPlusBtn = AddToolbarButton(row, "+", () => AdjustPrimaryParam(+1), minWidth: 32.0f);

        _undoBtn = AddToolbarButton(row, LocalizationService.Tr("map_editor.undo"), PerformUndo);
        _redoBtn = AddToolbarButton(row, LocalizationService.Tr("map_editor.redo"), PerformRedo);
        _saveBtn = AddToolbarButton(row, LocalizationService.Tr("map_editor.save"), () => SaveDeltas(includeCheckpoint: true));
        _clearBtn = AddToolbarButton(row, LocalizationService.Tr("map_editor.clear"), PerformClear);

        _statusPanel = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorRight = 0.5f,
            AnchorTop = 1.0f,
            AnchorBottom = 1.0f,
            OffsetLeft = -580.0f,
            OffsetTop = -44.0f,
            OffsetRight = 580.0f,
            OffsetBottom = -10.0f,
            MouseFilter = Control.MouseFilterEnum.Stop,
        };
        _hudLayer.AddChild(_statusPanel);

        _statusLabel = new Label
        {
            Text = LocalizationService.Tr("map_editor.title"),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
        };
        _statusPanel.AddChild(_statusLabel);
    }

    private Button AddToolbarButton(HBoxContainer row, string text, Action action, float minWidth = 78.0f)
    {
        var btn = new Button
        {
            Text = text,
            CustomMinimumSize = new Vector2(minWidth, 32.0f),
        };
        btn.Pressed += action;
        row.AddChild(btn);
        _toolbarFocusChain.Add(btn);
        return btn;
    }

    private void OnPaletteSelected(long index)
    {
        if (_syncingUi || index < 0)
        {
            return;
        }

        if (_model.ActiveTool == MapEditorTool.PaintGround)
        {
            _model.SelectedBrush = (GroundBrushKind)index;
            _statusMessage = LocalizationService.Tr("map_editor.status.brush", LocalizedBrushName(_model.SelectedBrush));
        }
        else
        {
            _model.SelectedKind = (EditorPlaceableKind)index;
            _statusMessage = LocalizationService.Tr("map_editor.status.object", LocalizedPlaceableName(_model.SelectedKind));
        }

        UpdateCursorVisuals();
        UpdateStatusBar();
    }

    private void SyncToolbarState()
    {
        if (_placeBtn is null)
        {
            return;
        }

        _syncingUi = true;
        try
        {
            AccessibilityPalette palette = GameSettings.CurrentPalette;
            Color activeCol = UiAccessibility.ToColor(palette.FocusHighlight);
            Color normalCol = UiAccessibility.ToColor(palette.TextPrimary);

            _placeBtn.AddThemeColorOverride(
                "font_color", _model.ActiveTool == MapEditorTool.PlaceObject ? activeCol : normalCol);
            _removeBtn.AddThemeColorOverride(
                "font_color", _model.ActiveTool == MapEditorTool.RemoveObject ? activeCol : normalCol);
            _paintBtn.AddThemeColorOverride(
                "font_color", _model.ActiveTool == MapEditorTool.PaintGround ? activeCol : normalCol);

            SyncToolbarLocalizedLabels();
            _paletteOption.Clear();
            if (_model.ActiveTool == MapEditorTool.PaintGround)
            {
                for (int i = 0; i <= (int)GroundBrushKind.Grass; i++)
                {
                    _paletteOption.AddItem(LocalizedBrushName((GroundBrushKind)i), i);
                }

                _paletteOption.Select((int)_model.SelectedBrush);
                _paramLabel.Text = LocalizationService.Tr("map_editor.param.rad", _model.BrushRadiusMeters.ToString("F0", CultureInfo.InvariantCulture));
            }
            else
            {
                for (int i = 0; i <= (int)EditorPlaceableKind.Flak88; i++)
                {
                    _paletteOption.AddItem(LocalizedPlaceableName((EditorPlaceableKind)i), i);
                }

                _paletteOption.Select((int)_model.SelectedKind);
                _paramLabel.Text = LocalizationService.Tr("map_editor.param.yaw", _model.BrushYawDeg.ToString("F0", CultureInfo.InvariantCulture));
            }

            _undoBtn.Disabled = !_model.CanUndo;
            _redoBtn.Disabled = !_model.CanRedo;
            _saveBtn.Text = _model.IsDirty ? LocalizationService.Tr("map_editor.save_dirty") : LocalizationService.Tr("map_editor.save");
        }
        finally
        {
            _syncingUi = false;
        }
    }

    private void UpdateStatusBar()
    {
        if (_statusLabel is null)
        {
            return;
        }

        _statusLabel.Text = FormatLocalizedStatusBar();
    }
}
