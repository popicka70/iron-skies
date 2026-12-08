using System;
using System.Collections.Generic;
using System.IO;
using Godot;

namespace IronSkies.Game;

/// <summary>
/// Interactive viewer for every shipped aircraft. Orbit with the right mouse
/// button, zoom with the wheel, pick a predefined view or fly free, and save
/// snapshots to disk. Also drives the scripted batch snapshot mode used by
/// <c>tools/capture_aircraft_snapshots.sh</c>:
///
///   godot --path game -- --gallery --gallery-shot-all &lt;dir&gt;
///   godot --path game -- --gallery --gallery-aircraft bf109-g6 --gallery-view front \
///       --gallery-shot shot.png
/// </summary>
public sealed partial class Gallery : Node3D
{
    private sealed record AircraftInfo(string Id, string ShortName, string FullName);

    private static readonly AircraftInfo[] Aircraft =
    {
        new("spitfire-mk9", "Spitfire LF Mk IX", "Supermarine Spitfire LF Mk IX"),
        new("bf109-g6", "Bf 109 G-6", "Messerschmitt Bf 109 G-6"),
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

    private Camera3D _camera = null!;
    private CanvasLayer _ui = null!;
    private Label _title = null!;
    private Label _distanceLabel = null!;
    private Label _status = null!;
    private HSlider _distanceSlider = null!;
    private ItemList _aircraftList = null!;
    private ItemList _viewList = null!;
    private AircraftVisual? _visual;
    private Node3D? _aircraftRoot;

    private int _aircraftIndex;
    private float _yawDeg;
    private float _pitchDeg = 20.0f;
    private float _distance = 16.0f;
    private float _fitDistance = 16.0f;
    private float _targetHeight = 1.5f;
    private bool _dragging;
    private bool _batchMode;
    private bool _syncingLists;
    private string? _shotAllDirectory;
    private string? _shotPath;
    private bool _keepUi;
    private int _viewIndex;

    public override void _Ready()
    {
        // --no-merge renders the pre-merge baseline (spec 0011 W2-09 rework): the
        // same camera and views with the static-surface merge disabled, so the
        // merge-on/off renders can be compared per pixel.
        AircraftVisual.MergeEnabled = !HasFlag("--no-merge");
        GameSettings.Load();
        GameSettings.ApplyCommandLineOverrides(OS.GetCmdlineUserArgs());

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

        // Optional explicit orbit override (after the preset view is applied below).
        float? cliYaw = float.TryParse(ReadOption("--gallery-yaw"), out float yaw)
            ? yaw : null;
        float? cliPitch = float.TryParse(ReadOption("--gallery-pitch"), out float pitch)
            ? pitch : null;
        float? cliDistance =
            float.TryParse(ReadOption("--gallery-distance"), out float distance)
                ? distance : null;

        SelectAircraft(_aircraftIndex);
        ApplyView(Views[_viewIndex]);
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

        _syncingLists = true;
        _aircraftList.Select(_aircraftIndex);
        _viewList.Select(_viewIndex);
        _syncingLists = false;

        _shotAllDirectory = ReadOption("--gallery-shot-all");
        _shotPath = ReadOption("--gallery-shot");
        _keepUi = HasFlag("--gallery-keep-ui");
        if (_shotAllDirectory is not null || _shotPath is not null)
        {
            _batchMode = true;
            _ = RunBatchAsync();
        }
    }

    public override void _Process(double delta)
    {
        UpdateCamera();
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
                SetDistance(_distance * 0.9f);
                GetViewport().SetInputAsHandled();
                return;
            }

            if (mouseButton.ButtonIndex == MouseButton.WheelDown && mouseButton.Pressed)
            {
                SetDistance(_distance * 1.1f);
                GetViewport().SetInputAsHandled();
                return;
            }
        }

        if (@event is InputEventMouseMotion motion && _dragging)
        {
            _yawDeg -= motion.Relative.X * 0.35f;
            _pitchDeg = Mathf.Clamp(_pitchDeg - motion.Relative.Y * 0.25f, -12.0f, 85.0f);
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
        }
    }

    private void BuildEnvironment()
    {
        World.SkyAtmosphereApplier.ResetToMidday();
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

        var environment = new Godot.Environment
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
        AddChild(new WorldEnvironment { Environment = environment });

        var sun = new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-42.0f, -35.0f, 0.0f),
            LightEnergy = 1.35f,
            ShadowEnabled = true,
            DirectionalShadowMaxDistance = 60.0f,
        };
        AddChild(sun);

        var fill = new DirectionalLight3D
        {
            RotationDegrees = new Vector3(-18.0f, 140.0f, 0.0f),
            LightEnergy = 0.40f,
            LightColor = new Color(0.78f, 0.82f, 0.90f),
            ShadowEnabled = false,
        };
        AddChild(fill);
        GraphicsQualityApplier.Apply(
            environment,
            GetViewport(),
            sun,
            GameSettings.GraphicsQuality,
            applyShadowDistance: false,
            applyVolumetricAndSdfgi: false);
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
            Fov = 50.0f,
            Near = 0.1f,
            Far = 2600.0f,
        };
        AddChild(_camera);
        _camera.MakeCurrent();
    }

    private void BuildUi()
    {
        _ui = new CanvasLayer();
        AddChild(_ui);

        var title = new Label
        {
            Text = "AIRCRAFT GALLERY",
            HorizontalAlignment = HorizontalAlignment.Center,
        };
        title.AddThemeFontSizeOverride("font_size", 26);
        title.AddThemeColorOverride("font_color", new Color(0.13f, 0.15f, 0.17f));
        title.AnchorLeft = 0.5f;
        title.AnchorRight = 0.5f;
        title.OffsetLeft = -260.0f;
        title.OffsetRight = 260.0f;
        title.OffsetTop = 14.0f;
        _ui.AddChild(title);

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

        // Left panel: aircraft list + view list.
        var panel = new PanelContainer
        {
            AnchorLeft = 0.0f,
            AnchorTop = 0.0f,
            AnchorRight = 0.0f,
            AnchorBottom = 1.0f,
            OffsetLeft = 14.0f,
            OffsetTop = 90.0f,
            OffsetBottom = -14.0f,
            CustomMinimumSize = new Vector2(280.0f, 0.0f),
        };
        var style = new StyleBoxFlat
        {
            BgColor = new Color(0.075f, 0.095f, 0.11f, 0.88f),
            BorderColor = new Color(0.22f, 0.27f, 0.25f),
            BorderWidthLeft = 1,
            BorderWidthTop = 1,
            BorderWidthRight = 1,
            BorderWidthBottom = 1,
            ContentMarginLeft = 14.0f,
            ContentMarginRight = 14.0f,
            ContentMarginTop = 12.0f,
            ContentMarginBottom = 12.0f,
        };
        panel.AddThemeStyleboxOverride("panel", style);
        _ui.AddChild(panel);

        var column = new VBoxContainer();
        column.AddThemeConstantOverride("separation", 6);
        panel.AddChild(column);

        var aircraftHeader = new Label { Text = "AIRCRAFT" };
        aircraftHeader.AddThemeFontSizeOverride("font_size", 12);
        aircraftHeader.AddThemeColorOverride("font_color", new Color(0.55f, 0.62f, 0.58f));
        column.AddChild(aircraftHeader);

        _aircraftList = new ItemList
        {
            CustomMinimumSize = new Vector2(0.0f, 132.0f),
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

        var viewHeader = new Label { Text = "VIEWS" };
        viewHeader.AddThemeFontSizeOverride("font_size", 12);
        viewHeader.AddThemeColorOverride("font_color", new Color(0.55f, 0.62f, 0.58f));
        column.AddChild(viewHeader);

        _viewList = new ItemList
        {
            CustomMinimumSize = new Vector2(0.0f, 285.0f),
            SelectMode = ItemList.SelectModeEnum.Single,
        };
        foreach (ViewDefinition view in Views)
        {
            _viewList.AddItem(view.Name);
        }

        _viewList.ItemSelected += index =>
        {
            if (!_syncingLists)
            {
                ApplyView(Views[index]);
            }
        };
        column.AddChild(_viewList);

        column.AddChild(new Control { CustomMinimumSize = new Vector2(0.0f, 4.0f) });

        var snapshot = new Button
        {
            Text = "Take Snapshot (S)",
            CustomMinimumSize = new Vector2(0.0f, 40.0f),
        };
        snapshot.AddThemeFontSizeOverride("font_size", 16);
        snapshot.Pressed += () => SaveSnapshot(DefaultSnapshotPath());
        column.AddChild(snapshot);

        var back = new Button
        {
            Text = "Back to Menu (Esc)",
            CustomMinimumSize = new Vector2(0.0f, 34.0f),
        };
        back.Pressed += BackToMenu;
        column.AddChild(back);

        // Bottom bar: distance slider + hint.
        var bottom = new PanelContainer
        {
            AnchorLeft = 0.5f,
            AnchorRight = 0.5f,
            AnchorTop = 1.0f,
            AnchorBottom = 1.0f,
            OffsetLeft = -330.0f,
            OffsetRight = 330.0f,
            OffsetTop = -64.0f,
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
        _distanceSlider.ValueChanged += value => SetDistance((float)value);
        bottomColumn.AddChild(_distanceSlider);

        _distanceLabel = new Label
        {
            Text = "Distance: 16.0 m — hold Right Mouse to orbit, wheel to zoom",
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
        _status.OffsetTop = -88.0f;
        _status.OffsetBottom = -64.0f;
        _ui.AddChild(_status);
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

        var root = new Node3D { Name = "AircraftRoot" };
        AddChild(root);
        _aircraftRoot = root;

        var visual = new AircraftVisual();
        root.AddChild(visual);
        visual.Build(info.Id);
        visual.UpdateExternal(0.0, 0.0, 1.0, 0.0); // gear down, flaps neutral, prop parked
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
            root.Position = new Vector3(0.0f, -bounds.Position.Y, 0.0f);
            _targetHeight = bounds.Size.Y * 0.5f + 0.3f;
            float horizontal = Mathf.Max(bounds.Size.X, bounds.Size.Z);
            _fitDistance = Mathf.Clamp(horizontal * 1.15f, 8.0f, 60.0f);
        }
        else
        {
            _targetHeight = 1.5f;
            _fitDistance = 16.0f;
        }

        visual.UpdateGroundContactFlat(0.12, 1.0);

        _title.Text = info.FullName;
        _syncingLists = true;
        _aircraftList?.Select(_aircraftIndex);
        _syncingLists = false;

        if (resetView)
        {
            SetDistance(_fitDistance);
        }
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
        if (_distanceSlider is not null)
        {
            _distanceSlider.SetValueNoSignal(_distance);
        }

        if (_distanceLabel is not null)
        {
            _distanceLabel.Text =
                $"Distance: {_distance:0.0} m — hold Right Mouse to orbit, wheel to zoom";
        }
    }

    private void UpdateCamera()
    {
        float yaw = Mathf.DegToRad(_yawDeg);
        float pitch = Mathf.DegToRad(_pitchDeg);
        Vector3 target = new(0.0f, _targetHeight, 0.0f);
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
                _status.Text = $"Saved {path}";
            }
        }
        else
        {
            GD.PushError($"Gallery snapshot failed: {error}");
        }
    }

    private async System.Threading.Tasks.Task RunBatchAsync()
    {
        // Let the first frames render before grabbing pixels.
        await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

        try
        {
            if (_shotPath is not null)
            {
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
        LoadingScreen.Go("res://scenes/Launcher.tscn", "Returning to the menu");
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
